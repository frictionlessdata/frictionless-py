from __future__ import annotations

import inspect
import io
import json
import os
import pprint
import re
from collections.abc import Mapping
from copy import deepcopy
from pathlib import Path
from typing import (
    TYPE_CHECKING,
    Any,
    ClassVar,
    Dict,
    Generator,
    List,
    Optional,
    Set,
    Type,
    Union,
)
from urllib.parse import urlparse

import attrs
from typing_extensions import Self

from .. import helpers, settings, types
from ..exception import FrictionlessException
from ..platform import platform
from ..vendors import stringcase
from .context import ValidationContext

if TYPE_CHECKING:
    from referencing import Resource

    from ..error import Error
    from ..report import Report


class Metadata:
    """Metadata representation

    This class provides functionality for serialization / deserialization of
    python child classes to descriptors.

    A **descriptor** is a JSON serializable `dict`.
    A **profile** is a JSON Schema dict that sets expectations on the format
    of the descriptor.

    For proper functioning a child class must be decorated by
    "@attrs.define(kw_only=True, repr=False)" and ensure that
    "Metadata.__attrs_post_init__" is called :

    - `kw_only=True` is required because this class will need explicit
      keywords to be able to track which properties have been set at
      initialization (see implementation of `__new__`, which uses the keyword
      arguments `kwargs`)
    - `repr=False` is to avoid `attrs` to overwrite the inherited `__repr__`
      function defined in this class.

    """

    custom: dict[str, Any] = {}
    """
    List of custom parameters. Any extra property will be added
    to the custom property.

    A "custom" property is an additional property to the ones expected by the
    classe's "profile" (See the "metadata_profile_*" properties)
    """

    _schema_profile: Optional[str] = None
    """
    `$schema` property value, a JSON-schema profile URL this metadata follows.
    It is (de)serialized specially in `metadata_import`/`metadata_export` because
    `$schema` is not a valid Python identifier.
    """

    metadata_v2_profile = None
    """
    Canonical Data Package v2 profile URL of this class, used by `upgrade` to
    set the root `$schema` (e.g. "https://datapackage.org/profiles/2.0/
    datapackage.json" for a package). `None` when the class has no versioned
    profile (e.g. a field).
    """

    def __new__(cls, *args: Any, **kwargs: Any):
        obj = super().__new__(cls)
        obj.custom = obj.custom.copy()
        obj.metadata_defaults = cls.metadata_defaults.copy()
        obj.metadata_assigned = cls.metadata_assigned.copy()
        obj.metadata_assigned.update(kwargs.keys())
        return obj

    def __attrs_post_init__(self):
        self.metadata_initiated = True

    def __setattr__(self, name: str, value: Any):
        """Side effects when setting a property

        Properties starting with `_` or `metadata_` have no side effects.

        For all other properties, the "metatdata_assigned" and
        "metatadata_defaults" are update, depending of if the value has been
        set explicitely or implicitely as the default respectively.
        """
        if not name.startswith(("_", "metadata_")):
            if self.metadata_initiated:
                if value is not None:
                    self.metadata_assigned.add(name)
                elif name in self.metadata_assigned:
                    self.metadata_assigned.remove(name)
            elif isinstance(value, (list, dict)):
                self.metadata_defaults[name] = value.copy()  # type: ignore
            elif isinstance(value, type):
                self.metadata_defaults[name] = value.__dict__.copy()  # type: ignore
        super().__setattr__(name, value)

    def __repr__(self) -> str:
        """Prints the descriptor of the object"""
        return pprint.pformat(self.to_descriptor(), sort_dicts=False)

    @property
    def description_html(self) -> str:
        """Description in HTML"""
        description = getattr(self, "description", "")
        try:
            html = platform.marko.convert(description)
            html = html.replace("\n", "")
            return html
        except Exception:
            return ""

    @property
    def description_text(self) -> str:
        """Description in Text"""

        class HTMLFilter(platform.html_parser.HTMLParser):
            text = ""

            def handle_data(self, data: str):
                self.text += data
                self.text += " "

        parser = HTMLFilter()
        parser.feed(self.description_html)
        return parser.text.strip()

    # Defined

    def list_defined(self) -> List[str]:
        """Returns a list of all properties that have been defined.

        TODO : the difference with metadata_assigned is that it lists values
        that are set in the class that are different from `metadata_defaults`.
        How is that possible, I thought metadata_defaults can only be set to
        the defaults ?
        """
        defined = list(self.metadata_assigned)

        for name, default in self.metadata_defaults.items():
            value = getattr(self, name, None)
            if isinstance(value, type):
                value = value.__dict__.copy()  # type: ignore
            if value != default:
                defined.append(name)
        return defined

    def add_defined(self, name: str) -> None:
        self.metadata_assigned.add(name)

    def has_defined(self, name: str) -> bool:
        """Whether a property has been defined explicitely"""
        return name in self.list_defined()

    def get_defined(self, name: str, *, default: Any = None) -> Any:
        """Retrieve the value of a property if it has been explicitely
        assigned, or return a default value otherwise"""
        if self.has_defined(name):
            return getattr(self, name)

        return default

    def set_not_defined(self, name: str, value: Any, *, distinct: bool = False) -> None:
        """If no property with "name" has already been assigned, then assign
        "value" to this property, but without the side effects of setting an
        attribute (see
        `__setattr__`, in particular, "has_defined(name)" will still return
        False after definition).

        Setting `distinct=True` will prevent from overwriting an already set
        (including default values or values set with this method already)
        """
        if not self.has_defined(name) and value is not None:
            if distinct and getattr(self, name, None) == value:
                return
            setattr(self, name, value)

    # Validate

    @classmethod
    def validate_descriptor(
        cls,
        descriptor: Union[types.IDescriptor, str],
        *,
        basepath: Optional[str] = None,
    ) -> Report:
        """Validate a descriptor

        To do so, it tries to convert a descriptor into a class instance, and
        report errors it has encountered (if any)
        """
        errors = []
        timer = helpers.Timer()
        try:
            cls.from_descriptor(descriptor, basepath=basepath)
        except FrictionlessException as exception:
            errors = exception.reasons if exception.reasons else [exception.error]
        return platform.frictionless.Report.from_validation(
            time=timer.time, errors=errors
        )

    # Convert

    # TODO: remove
    @classmethod
    def from_options(cls, *args: Any, **options: Any) -> Self:
        return cls(*args, **helpers.remove_non_values(options))

    @classmethod
    def from_descriptor(
        cls,
        descriptor: Union[types.IDescriptor, str],
        allow_invalid: bool = False,
        **options: Any,
    ) -> Self:
        """Constructs an instance from a descriptor.

        This method will identify the most specialized Class and instantiate
        it given information provided in the descriptor.

        "descriptor" can be provided as a path to a descriptor file. The path
        can be relative to a base path provided as an option with the name
        "basepath".

        If `allow_invalid = True`, the class creation will try to continue
        despite the descriptor having errors.

        The optional "datapackage_version" option is the Data Package standard
        version imposed by an ancestor (top-down inheritance); it seeds the
        validation and the import, overriding the descriptor's own `$schema`.
        """
        descriptor_path = None
        inherited_version = options.pop("datapackage_version", None)

        if isinstance(descriptor, str):
            descriptor_path = descriptor
            basepath = options.pop("basepath", None)
            descriptor = helpers.join_basepath(descriptor, basepath)
            if "basepath" in inspect.signature(cls.__init__).parameters:
                options["basepath"] = helpers.parse_basepath(descriptor)

        descriptor = cls.metadata_retrieve(descriptor)

        # TODO: remove in v6
        # Transform with a base class in case the type is not available
        cls.metadata_transform(descriptor)

        expected_type = descriptor.get("type")

        # python class "type" property, if present, has precedence over descriptor type
        class_type = vars(cls).get("type")
        if isinstance(class_type, str):
            expected_type = class_type

        # Get the most specialized class associated with the expected_type
        # (defaults to the current class if `expected_type` is `None`)
        Class = cls.metadata_select_class(expected_type)
        Error = Class.metadata_Error or platform.frictionless_errors.MetadataError

        Class.metadata_transform(descriptor)
        context = ValidationContext(datapackage_version=inherited_version)
        errors = list(Class.metadata_validate(descriptor, context=context))

        if not allow_invalid:
            if errors:
                error = Error(note="descriptor is not valid")
                raise FrictionlessException(error, reasons=errors)

        metadata = Class.metadata_import(
            descriptor,
            datapackage_version=inherited_version,
            **helpers.remove_non_values(options),
        )
        if descriptor_path:
            metadata.metadata_descriptor_path = descriptor_path
            metadata.metadata_descriptor_initial = metadata.to_descriptor()
        return metadata  # type: ignore

    def to_descriptor(
        self, *, validate: bool = False, upgrade: bool = False
    ) -> types.IDescriptor:
        """Export the instance as a descriptor.

        The descriptor is a canonical form of the metadata: it preserves all
        the information the instance holds, but is not guaranteed to be
        syntactically identical to the descriptor the instance was created
        from (equivalent notations are normalized). Exporting is idempotent:
        re-importing the result and exporting it again returns the same
        descriptor.

        If `validate = True`, the descriptor will additionally be validated.

        If `upgrade = True`, the descriptor (and its children) is first
        transformed into the Data Package v2 form — see `upgrade`.
        """
        descriptor = self.metadata_export()
        if upgrade:
            descriptor = type(self)._upgrade_descriptor(descriptor)
        if validate:
            Error = self.metadata_Error or platform.frictionless_errors.MetadataError
            # Seed the context with the version inherited at import time (if
            # any): a detached instance keeps the semantics of its tree.
            # An upgraded descriptor is self-contained (its version is
            # declared at the root): it is validated positionally
            context = ValidationContext(
                datapackage_version=None
                if upgrade
                else getattr(self, "_datapackage_version", None)
            )
            errors = list(self.metadata_validate(descriptor, context=context))
            if errors:
                error = Error(note="descriptor is not valid")
                raise FrictionlessException(error, reasons=errors)
        return descriptor

    def to_descriptor_source(self) -> Union[types.IDescriptor, str]:
        """Export metadata as a descriptor or a descriptor path"""
        descriptor = self.to_descriptor()
        if self.metadata_descriptor_path:
            if self.metadata_descriptor_initial == descriptor:
                return self.metadata_descriptor_path
        return descriptor

    def to_copy(self, **options: Any) -> Self:
        """Create a copy of the metadata

        The copy keeps the Data Package version the instance inherited from
        its ancestors (if any), so that a detached copy validates like it did
        within its tree.
        """
        options.setdefault(
            "datapackage_version", getattr(self, "_datapackage_version", None)
        )
        return type(self).from_descriptor(self.to_descriptor(), **options)

    def upgrade(self) -> Self:
        """Upgrade this metadata to the Data Package v2 standard

        Returns a new instance (this one is left untouched) whose descriptor
        tree — this object and its children — is transformed into the v2
        form: the root gets `$schema` (as its first property) set to the
        canonical v2 profile of the class, the legacy `profile` property is
        migrated (a custom URL is retained in `$schema`; a
        "tabular-data-resource" profile becomes "type": "table"), and
        `$schema` never appears on children (it is removed: a `$schema` may
        be provided at the root only).

        A `$schema` or `profile` pointing to a custom profile URL is kept
        as-is: an automatic upgrade of a custom profile is not possible (its
        upgrade path is up to its author).
        """
        return type(self).from_descriptor(self.to_descriptor(upgrade=True))

    def to_dict(self) -> types.IDescriptor:
        """Export metadata as dictionary (alias for "to_descriptor")"""
        return self.to_descriptor()

    def to_json(
        self, path: Optional[str] = None, encoder_class: Optional[Any] = None
    ) -> str:
        """Save metadata as a json

        Parameters:
            path (str): target path
        """
        Error = self.metadata_Error or platform.frictionless_errors.MetadataError
        text = helpers.to_json(self.to_descriptor(), encoder_class=encoder_class)
        if path:
            try:
                helpers.write_file(path, text)
            except Exception as exc:
                raise FrictionlessException(Error(note=str(exc))) from exc
        return text

    def to_yaml(self, path: Optional[str] = None) -> str:
        """Save metadata as a yaml

        Parameters:
            path (str): target path
        """
        Error = self.metadata_Error or platform.frictionless_errors.MetadataError
        text = helpers.to_yaml(self.to_descriptor())
        if path:
            try:
                helpers.write_file(path, text)
            except Exception as exc:
                raise FrictionlessException(Error(note=str(exc))) from exc
        return text

    def to_markdown(self, path: Optional[str] = None, table: bool = False) -> str:
        """Convert metadata as a markdown

        This feature has been contributed to the framework by Ethan Welty (@ezwelty):
        - https://github.com/frictionlessdata/frictionless-py/issues/837

        Parameters:
            path (str): target path
            table (bool): if true converts markdown to tabular format
        """
        Error = self.metadata_Error or platform.frictionless_errors.MetadataError
        mapper = platform.frictionless_formats.markdown.MarkdownMapper()
        text = mapper.write_metadata(self, table=table)  # type: ignore
        if path:
            try:
                helpers.write_file(path, text)
            except Exception as exc:
                raise FrictionlessException(Error(note=str(exc))) from exc
        return text

    # Metadata

    metadata_type: ClassVar[str]
    metadata_Error: ClassVar[Optional[Type[Error]]] = None
    metadata_profile: ClassVar[Dict[str, Any]] = {}
    """A JSON Schema like dictionary that defines the expected format of the descriptor"""

    metadata_profile_patch: ClassVar[Dict[str, Any]] = {}
    """Change to the expected format of the descriptor

    This will usually be used by child classes to amend and build upon the
    descriptor of their parent.
    """

    metadata_profile_merged: ClassVar[Dict[str, Any]] = {}
    """Provides a consolidated definition of the descriptor, taking into
    account a `metadata_profile` and all `metadata_profile_patch`es that
    apply.
    """

    metadata_initiated: bool = False
    """Is set to true when the class initialization is finished"""

    metadata_assigned: Set[str] = set()
    """Set of all names of properties to which a value (different from None)
    has been _explicitely_ assigned (including with explicit arguments at
    object initialization)"""

    metadata_defaults: Dict[str, Any] = {}
    """Names and values of properties that have not been
    explicitely set, and that have been set to a default value instead"""

    metadata_descriptor_path: Optional[str] = None
    """Descriptor file path
    If applicable, i.e. if a class has been instantiated with
    a descriptor read from a file
    """

    metadata_descriptor_initial: Optional[types.IDescriptor] = None
    """Descriptor used for class instantiation
    If applicable, i.e. if a class has been instantiated with
    a descriptor
    """

    @classmethod
    def metadata_select_class(cls, type: Optional[str]) -> Type[Metadata]:
        """Allows to specify a more specialized class for the "type" given as
        input

        When a class can be dispatched into several different more
        specialized classes, this function makes the link between the type and
        the class.

        Otherwise, "type" is expected to be None, and the current class is
        returned.
        """
        if type:
            note = f'unsupported type for "{cls.metadata_type}": {type}'
            Error = cls.metadata_Error or platform.frictionless_errors.MetadataError
            raise FrictionlessException(Error(note=note))
        return cls

    @classmethod
    def metadata_select_property_class(cls, name: str) -> Optional[Type[Metadata]]:
        """Defines the class to use with a given property's metadata

        Complex properties are likely to have their own python class,
        inheriting from Metadata. If this is the case, this method should
        return this class when called with the property name as "name".
        """
        pass

    @classmethod
    def metadata_ensure_profile(cls):
        """Consolidates `metadata_profile` and `metadata_profile_patch`es

        All patches are applied, in order from parent to child, in case of
        multiple successive inheritance.
        """
        if not cls.__dict__.get("metadata_profile_merged", None):
            cls.metadata_profile_merged = cls.metadata_profile
            for subcls in reversed(cls.mro()):
                cls.metadata_profile_merged = helpers.merge_jsonschema(
                    cls.metadata_profile_merged,
                    getattr(subcls, "metadata_profile_patch", {}),
                )
        return cls.metadata_profile_merged

    @classmethod
    def metadata_retrieve(
        cls,
        descriptor: Union[types.IDescriptor, str, Path],
        *,
        size: Optional[int] = None,
    ) -> types.IDescriptor:
        """Copy or fetch the "descriptor" as a dictionnary.

        If "descriptor" is a string or Path, then it is interpreted as a
        (possibly remote) path to a descriptor file.

        The content of the file is expected to be in JSON format, except if
        the filename has an explicit `.yaml` extension.

        """
        try:
            if isinstance(descriptor, Mapping):
                return deepcopy(descriptor)

            # Types are tested explicitely,
            # for providing feedback to users that do not comply with
            # the function signature and provide a wrong type
            if isinstance(descriptor, (str, Path)):  # type: ignore
                # descriptor is read from (possibly remote) file
                if isinstance(descriptor, Path):
                    descriptor = str(descriptor)

                if helpers.is_remote_path(descriptor):
                    # Same timeout as remote data (imported locally to avoid
                    # a circular import)
                    from ..schemes.remote.settings import DEFAULT_HTTP_TIMEOUT

                    session = platform.frictionless.system.http_session
                    response = session.get(
                        descriptor, stream=True, timeout=DEFAULT_HTTP_TIMEOUT
                    )
                    response.raise_for_status()
                    response.raw.decode_content = True
                    content = response.raw.read(size).decode("utf-8")
                    response.close()
                else:
                    with open(descriptor, encoding="utf-8") as file:
                        content = file.read(size)

                if descriptor.endswith(".yaml"):
                    metadata = platform.yaml.safe_load(io.StringIO(content))
                else:
                    metadata = json.loads(content)

                assert isinstance(metadata, dict)
                return metadata  # type: ignore

            raise TypeError("descriptor type is not supported")

        except Exception as exception:
            Error = cls.metadata_Error or platform.frictionless_errors.MetadataError
            reason = _network_error_note(exception)
            note = f'cannot retrieve metadata "{descriptor}" because "{reason}"'
            raise FrictionlessException(Error(note=note)) from exception

    @classmethod
    def metadata_retrieve_json_schema(
        cls,
        uri: str,
        *,
        context: ValidationContext,
    ) -> Resource:
        """Retrieve the JSON Schema referenced by a profile's "$ref"

        A local "$ref" follows the same safety rules as the profile path: when
        untrusted, it must come from a local profile and resolve inside the
        current working directory. Only http(s) and local "$ref"s are supported.
        The JSON Schemas are cached in the validation context, so that each one
        is retrieved only once per validation.
        """
        # Imported locally, as jsonschema (which imports it anyway) is lazily loaded
        from urllib.request import url2pathname

        from referencing import Resource
        from referencing.jsonschema import DRAFT202012

        Error = cls.metadata_Error or platform.frictionless_errors.MetadataError
        trusted = platform.frictionless.system.trusted

        def unsafe() -> FrictionlessException:
            # The error avoids to disclose the path
            return FrictionlessException(
                Error(
                    note='"$ref" path is not safe '
                    "(see the Advanced topics > Security documentation)"
                )
            )

        path = uri
        url = urlparse(uri)
        scheme = url.scheme
        if scheme == "file":
            # Accept only recognized authorities:
            #  - "local_token": a "$ref" resolved against a local profile carries
            #    this random sentinel as its authority (set in `metadata_validate`);
            #    always accepted, because the profile was loaded by the validator
            #    itself.
            #  - "" / "localhost": a "file:" URI written literally in a document;
            #    only accepted when trusted, since an untrusted document must not
            #    read local files.
            # Any other authority denotes a remote host (e.g. an SMB share on
            # Windows, a remote file server): this retriever handles local files
            # only, and such a host is an SSRF vector, so it is rejected
            # regardless of trust.
            hosts = [context.local_token] + (["", "localhost"] if trusted else [])
            if url.netloc not in hosts:
                raise unsafe()
            path = url2pathname(url.path)

            # Path-safety, only in untrusted mode: the path is only accepted
            # if inside the current working directory
            if not trusted:
                try:
                    path = os.path.relpath(path)
                except ValueError:  # different drive on Windows
                    raise unsafe()
                if not helpers.is_safe_path(path):
                    raise unsafe()
        elif scheme in ("http", "https"):
            pass
        elif helpers.is_remote_path(uri):
            note = f'"$ref" scheme "{scheme}" is not supported'
            raise FrictionlessException(Error(note=note))
        elif not trusted:
            # A plain path is not resolved against a local profile
            raise unsafe()

        cache = context.json_schema_cache
        if uri not in cache:
            cache[uri] = Resource.from_contents(
                cls.metadata_retrieve(path),
                default_specification=DRAFT202012,
            )
        return cache[uri]

    @classmethod
    def metadata_transform(cls, descriptor: types.IDescriptor):
        """Transform the descriptor inplace before serializing into a python class
        instance.

        The transformation applies recursively to any property handled with
        `metadata_select_property_class(name)`.

        The actual transformation steps are defined by child classes, which must call
        `super().metadata_transform` to ensure recursive transformation.

        This can be used for instance for retrocompatibility, converting
        former descriptors into new ones.
        """
        profile = cls.metadata_ensure_profile()
        for name in profile.get("properties", {}):
            value = descriptor.get(name)
            Class = cls.metadata_select_property_class(name)
            if Class:
                if isinstance(value, list):
                    for item in value:  # type: ignore
                        if isinstance(item, dict):
                            type = item.get("type")  # type: ignore
                            ItemClass = Class.metadata_select_class(type)  # type: ignore
                            ItemClass.metadata_transform(item)  # type: ignore
                elif isinstance(value, dict):
                    Class.metadata_transform(value)  # type: ignore

    @classmethod
    def metadata_validate(
        cls,
        descriptor: types.IDescriptor,
        *,
        profile: Optional[Union[types.IDescriptor, str]] = None,
        error_class: Optional[Type[Error]] = None,
        context: Optional[ValidationContext] = None,
    ) -> Generator[Error, None, None]:
        """Validates a descriptor according to a profile

        A **profile** is a JSON Schema dict that sets expectations on the format
        of the descriptor.

        The profile to validate can be set explicitely ("profile" parameter),
        otherwise it defaults to the class profile.

        "context" carries the information shared down the recursion, such as
        the Data Package standard version resolved from an ancestor's `$schema`
        (top-down inheritance). An absent `$schema` resolves to an explicit
        "v1" (as mandated by the spec), a custom profile URL to "unknown"
        (gates accept a superset of v1 and v2); the resulting version is
        imposed on all children, whatever `$schema` they declare themselves.
        Subclasses read it (via `effective_datapackage_version`) to gate
        version-specific properties.
        """
        context = context or ValidationContext()
        Error = error_class
        if not Error:
            Error = cls.metadata_Error or platform.frictionless_errors.MetadataError

        profile = profile or cls.metadata_ensure_profile()
        profile_uri = None
        if isinstance(profile, str):
            # A base URI has to be absolute to resolve relative "$ref"s correctly
            profile_uri = profile
            if not helpers.is_remote_path(profile):
                # We set the URI's authority component to a random token
                # sentinel to tell relative "$ref"s resolved against it apart (see
                # `ValidationContext.local_token`)
                path_uri = Path(os.path.abspath(profile)).as_uri()
                profile_uri = path_uri.replace(
                    "file://", f"file://{context.local_token}", 1
                )
            profile = cls.metadata_retrieve(profile)

        # Imported locally, as jsonschema (which imports it anyway) is lazily loaded
        from referencing import Registry, Resource
        from referencing.jsonschema import DRAFT202012

        # "$ref"s retrieval
        registry = Registry(
            retrieve=lambda uri: cls.metadata_retrieve_json_schema(uri, context=context)
        )
        validator_class = platform.jsonschema.validators.validator_for(profile)  # type: ignore
        schema = profile
        if profile_uri:
            # The profile is registered under its URI and used as the root
            # document, so that its relative "$ref"s are resolved against it
            resource = Resource.from_contents(profile, default_specification=DRAFT202012)
            registry = registry.with_resource(profile_uri, resource)
            schema = {"$ref": profile_uri}
        validator = validator_class(schema, registry=registry)  # type: ignore
        try:
            errors = list(validator.iter_errors(descriptor))  # type: ignore
        except Exception as exception:
            # Our own error (raised while retrieving a "$ref") is more explicit
            # than the jsonschema wrapper around it
            reason = _profile_error_note(exception)
            note = f'failed to resolve json-schema profile because "{reason}"'
            raise FrictionlessException(Error(note=note)) from exception

        for error in errors:
            metadata_path = "/".join(map(str, error.path))  # type: ignore
            message = re.sub(r"\s+", " ", error.message)  # type: ignore
            note = message
            if metadata_path:
                note = f"{note} at property '{metadata_path}'"
            yield Error(note=note)

        version = cls.effective_datapackage_version(
            descriptor, context.datapackage_version
        )
        child_context = attrs.evolve(context, datapackage_version=version)
        for name in profile.get("properties", {}):
            value = descriptor.get(name)
            Class = cls.metadata_select_property_class(name)
            if Class:
                if isinstance(value, list):
                    for item in value:  # type: ignore
                        if isinstance(item, dict):
                            type = item.get("type")  # type: ignore
                            ItemClass = Class.metadata_select_class(type)  # type: ignore
                            yield from ItemClass.metadata_validate(
                                item,  # type: ignore
                                context=child_context,
                            )
                elif isinstance(value, dict):
                    yield from Class.metadata_validate(
                        value,  # type: ignore
                        context=child_context,
                    )

    @classmethod
    def _accepts_schema_profile(cls) -> bool:
        """Whether the class declares the `schema_profile` field (i.e. handles
        `$schema`). The `attrs.has` narrowing is kept local here to avoid
        polluting the type of `cls` in the callers."""
        return attrs.has(cls) and "_schema_profile" in attrs.fields_dict(cls)

    @staticmethod
    def _resolve_datapackage_version(
        schema_profile: Optional[str],
    ) -> types.IResolvedStandards:
        """Resolve the Data Package standard version from a profile URL.

        - a standard datapackage.org profile uses the version from its URL;
        - any custom profile URL resolves to "unknown": the version is known
          to nobody but the profile's author, so version gates accept a
          superset of v1 and v2.
        """
        if not schema_profile:
            return "v1"
        url = urlparse(schema_profile)
        if Metadata._is_standard_profile(schema_profile):
            match = re.search(r"/profiles/(\d+)\.\d+/", url.path)
            if match:
                if match.group(1) == "1":
                    return "v1"
                if match.group(1) == "2":
                    return "v2"
        return "unknown"

    @staticmethod
    def _is_standard_profile(schema_profile: str) -> bool:
        """Whether a `$schema` value is a datapackage.org standard profile
        URL (i.e. a profile this library knows how to upgrade)"""
        url = urlparse(schema_profile)
        return url.netloc == "datapackage.org" and re.search(
            r"/profiles/\d+\.\d+/", url.path
        ) is not None

    @classmethod
    def _upgrade_descriptor(
        cls, descriptor: types.IDescriptor, *, root: bool = True
    ) -> types.IDescriptor:
        """Transform a descriptor tree into the Data Package v2 form

        Root (only the root can declare `$schema`):
        - the legacy `profile` property is migrated: a custom profile URL is
          retained in `$schema` instead of the canonical v2 URL;
          "tabular-data-resource" becomes "type": "table"; other values
          (e.g. "data-package"/"data-resource") are dropped;
        - a `$schema` pointing to a standard profile is replaced by the
          canonical v2 profile of the class; a custom `$schema` URL is kept
          as-is (an automatic upgrade of a custom profile is not possible);
        - otherwise `$schema` is set (as the first property) to the canonical
          v2 profile of the class.

        Children: `$schema` is removed (root-only) and the same legacy
        `profile` handling is applied (a custom profile URL is kept in
        place: it cannot be expressed as a child `$schema`).
        """
        descriptor = dict(descriptor)

        # Children first: the same transformation as a root, but `$schema`
        # is root-only (removed, never added)
        profile = cls.metadata_ensure_profile()
        for name in profile.get("properties", {}):
            if name in ("$schema", "profile"):
                continue
            value = descriptor.get(name)
            if not isinstance(value, (dict, list)):
                continue
            ItemClass = cls.metadata_select_property_class(name)
            if not ItemClass:
                continue
            if isinstance(value, list):
                for ix, item in enumerate(value):  # type: ignore
                    if isinstance(item, dict):
                        TypedItemClass = ItemClass.metadata_select_class(
                            item.get("type")  # type: ignore
                        )
                        value[ix] = TypedItemClass._upgrade_descriptor(  # type: ignore
                            item, root=False  # type: ignore
                        )
            else:
                descriptor[name] = ItemClass._upgrade_descriptor(value, root=False)  # type: ignore

        # Legacy `profile` property (standards v1)
        profile_url = None
        profile_value = descriptor.pop("profile", None)
        if profile_value == settings.DEFAULT_TABULAR_RESOURCE_PROFILE:
            descriptor["type"] = "table"
        elif profile_value and urlparse(profile_value).netloc:
            # custom profile URL: retained (see the docstring)
            profile_url = profile_value

        if not root:
            descriptor.pop("$schema", None)  # a `$schema` is root-only
            if profile_url:
                descriptor["profile"] = profile_url
            return descriptor

        # `$schema` (first property) — only for the classes with a versioned
        # profile (a field, for instance, has nothing to declare)
        if cls.metadata_v2_profile:
            schema_profile = descriptor.pop("$schema", None)
            if profile_url:
                schema_profile = profile_url
            elif not schema_profile or cls._is_standard_profile(schema_profile):
                schema_profile = cls.metadata_v2_profile
            # else: a custom `$schema` URL is kept (see the docstring)
            descriptor = {"$schema": schema_profile, **descriptor}
        return descriptor

    @classmethod
    def effective_datapackage_version(
        cls,
        descriptor: types.IDescriptor,
        inherited: Optional[types.IResolvedStandards],
    ) -> types.IResolvedStandards:
        """Version imposed top-down on this descriptor and its descendants.

        An ancestor's resolved version wins (a descendant cannot escape it,
        whatever `$schema` it declares); otherwise the descriptor's own
        `$schema` sets the version. An absent `$schema` resolves to an
        explicit "v1" (as mandated by the spec): only `$schema` plays —
        a legacy `profile` coexisting with a `$schema` is ignored, so
        declaring both behaves exactly as `$schema` alone (full backward
        compatibility). A custom `$schema` URL resolves to "unknown" (its
        version is known to nobody but its author, so version gates accept
        a superset of v1 and v2).
        """
        if inherited is not None:
            return inherited
        schema_profile = descriptor.get("$schema")
        if schema_profile:
            return cls._resolve_datapackage_version(schema_profile)
        # An absent `$schema` is an explicit "v1" (as mandated by the spec)
        # for the classes that can declare one. A field never declares
        # `$schema`: a standalone field carries no version of its own and
        # only inherits one from its ancestors ("unknown": lax).
        return "v1" if cls._accepts_schema_profile() else "unknown"

    @classmethod
    def metadata_import(
        cls,
        descriptor: types.IDescriptor,
        *,
        with_basepath: bool = False,
        **options: Any,
    ) -> Self:
        """Deserialization of a descriptor to a class instance

        The deserialization and serialization must be lossless.

        The optional "datapackage_version" option is the version imposed by
        an ancestor (top-down inheritance); by default the version is
        resolved positionally from this descriptor. It is threaded to the
        children like in `metadata_validate`, and stored by the classes
        declaring the `_datapackage_version` field so that a detached
        validation keeps the tree semantics.
        """
        merged_options = {}
        profile = cls.metadata_ensure_profile()
        basepath = options.pop("basepath", None)
        inherited_version = options.pop("datapackage_version", None)
        version = inherited_version or cls.effective_datapackage_version(descriptor, None)

        # Special handling of `$schema`
        # Only the subclasses declaring the `schema_profile` field
        # accept the kwarg; for the others `$schema` is
        # left in the descriptor and round-trips through `custom`.
        if cls._accepts_schema_profile():
            schema_profile = descriptor.pop("$schema", None)
            if schema_profile is not None:
                merged_options.setdefault("schema_profile", schema_profile)  # type: ignore
        is_typed_class = isinstance(getattr(cls, "type", None), str)
        for name in profile.get("properties", {}):
            value = descriptor.pop(name, None)
            if value is None or value == {}:
                continue
            if name == "type" and is_typed_class:
                continue
            Class = cls.metadata_select_property_class(name)
            if Class:
                if isinstance(value, list):
                    for ix, item in enumerate(value):  # type: ignore
                        if isinstance(item, dict):
                            type = item.get("type")  # type: ignore
                            ItemClass = Class.metadata_select_class(type)  # type: ignore
                            value[ix] = ItemClass.metadata_import(
                                item,  # type: ignore
                                basepath=basepath,
                                datapackage_version=version,
                            )
                        elif isinstance(item, str):
                            value[ix] = Class.from_descriptor(
                                item, basepath=basepath, datapackage_version=version
                            )
                elif isinstance(value, dict):
                    value = Class.metadata_import(
                        value,  # type: ignore
                        basepath=basepath,
                        datapackage_version=version,
                    )
            merged_options.setdefault(stringcase.snakecase(name), value)  # type: ignore
        merged_options.update(options)  # type: ignore
        if attrs.has(cls) and "_datapackage_version" in attrs.fields_dict(cls):
            merged_options["datapackage_version"] = version
        if with_basepath:
            merged_options["basepath"] = basepath
        metadata = cls(**merged_options)
        metadata.custom = descriptor  # type: ignore
        return metadata

    def metadata_export(self, *, exclude: List[str] = []) -> types.IDescriptor:
        """Serialize class instance to descriptor

        The deserialization and serialization must be lossless
        """
        descriptor = {}
        profile = self.metadata_ensure_profile()
        for name, prop in profile.get("properties", {}).items():
            if name in exclude:
                continue
            if name != "type" and not self.has_defined(stringcase.snakecase(name)):  # type: ignore
                continue
            value = getattr(self, stringcase.snakecase(name), None)  # type: ignore
            Class = self.metadata_select_property_class(name)
            if value is None or (isinstance(value, dict) and value == {}):
                continue
            if Class:
                if isinstance(value, list):
                    # Some lists, such as package resources, require objects even
                    # when an unchanged item came from a descriptor file.
                    items = prop.get("items") if isinstance(prop, dict) else None
                    if isinstance(items, dict) and items.get("type") == "object":
                        value = [item.to_descriptor() for item in value]  # type: ignore
                    else:
                        value = [item.to_descriptor_source() for item in value]  # type: ignore
                else:
                    value = value.to_descriptor_source()  # type: ignore
                    if not value:
                        continue
            if isinstance(value, (list, dict)):
                value = deepcopy(value)  # type: ignore
            descriptor[name] = value

        # Special handling of `$schema`
        # The spec recommends `$schema` as the first property
        if self._schema_profile is not None:
            descriptor = {"$schema": self._schema_profile, **descriptor}

        descriptor.update(self.custom)  # type: ignore
        return descriptor  # type: ignore


def _profile_error_note(exception: Exception) -> str:
    """Return the note of a jsonschema profile validation failure

    The "$ref" retrieval errors raised by frictionless (in the "__cause__"
    chain) are more explicit than the jsonschema wrapper around them.

    The exceptions of the referencing library are reworded when they embed the
    referenced document in their message: a "$ref" can target any file of
    the working directory, whose content must not be disclosed.
    """
    # local import for a rarely-hit path
    from referencing import exceptions as referencing_exceptions

    cause = exception
    while cause is not None:
        if isinstance(cause, FrictionlessException):
            return cause.error.note
        if isinstance(cause, referencing_exceptions.PointerToNowhere):
            note = (
                f"JSON pointer '{cause.ref}' does not exist "
                "within the referenced document"
            )
            if cause.ref == "/":
                note += " (to point to the whole document, use '#')"
            return note
        if isinstance(cause, referencing_exceptions.NoSuchAnchor):
            return (
                f"anchor '{cause.anchor}' does not exist within the referenced document"
            )
        if isinstance(cause, referencing_exceptions.CannotDetermineSpecification):
            return "cannot determine the specification of the referenced document"
        cause = cause.__cause__
    return str(exception)


# urllib3 prefixes network error messages with the representation of the
# connection or pool, e.g. "HTTPSConnection(host='example.com', port=443): "
# (before 2.0, it is the default object repr,
# e.g. "<urllib3.connection.HTTPSConnection object at 0x...>: ")
_HTTP_CONNECTION_PREFIX = re.compile(
    r"^(<[^>]*>|\w*HTTPS?Connection(Pool)?\(host='[^']*', port=\d+\)):\s*"
)


def _network_error_note(exception: Exception) -> str:
    """Return a concise message for a network error

    A requests exception is verbose: it embeds the urllib3 representation of
    the pool and of the connection, repeating the URL and hiding the
    low-level cause behind nested parentheses and quotes. Only the
    informative tail is kept, e.g. "Failed to resolve 'example.com' ([Errno
    -2] Name or service not known)". Other exceptions are left unchanged.
    """
    requests = platform.requests
    if not isinstance(exception, (requests.ConnectionError, requests.Timeout)):
        return str(exception)

    # Unwrap the chain: requests wraps the urllib3 error ("args[0]"), which
    # itself wraps the low-level error (its "reason"). The low-level message
    # is its last argument ("args[-1]")
    error = exception.args[0] if exception.args else exception
    reason = getattr(error, "reason", None) or error
    args = getattr(reason, "args", None)
    note = args[-1] if args else reason
    return _HTTP_CONNECTION_PREFIX.sub("", str(note)) or str(exception)
