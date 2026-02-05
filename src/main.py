#! /usr/bin/python
# Copyright Notice:
# Copyright 2025 DMTF. All rights reserved.
# License: BSD 3-Clause License. For full text see link: https://github.com/DMTF/Redfish-Protobuf-Converter/blob/main/LICENSE.md

import json
import os
import re
import sys
import copy

from pprint import pprint

from jinja2 import Template

SCHEMA_LOCATION = "schema/"
PROTO_LOCATION = "output/"
STARTING_SCHEMA = "ServiceRoot"

class ProtoMessageTemplates():
    """
    Enum to hold the templates for Proto messages, fields, and enums.
    This allows for easy access and modification of templates.
    """
    IMPORT_TEMPLATE = """{% for import in imports %}import \"{{ import }}\";\n{% endfor %}"""

    SERVICE_TEMPLATE = """
service {{ service_name }} {\
    {% for rpc in rpcs %}
    rpc {{ rpc.name }} ({{ rpc.requestType }}) returns ({{ rpc.responseType }}) {}\
    {% endfor %}
}


"""

    GET_RESOURCE_TEMPLATE = """\
message Get{{ schema_name }}Request {
    redfish.odata.IdRef id = 1;
}

message Get{{ schema_name }}Response {
    {{ schema_name }} {{ schema_name }} = 1;
}

"""

    MESSAGE_TEMPLATE = """\
message {{ message_name }} {\
    {% for field in fields %}
    {% if field.repeated %}repeated {% else %}optional {% endif %}\
{{ field.type }} {{ field.name }} = {{ field.number }}\
{% if field.json_name %} [json_name = "{{ field.json_name }}"]{% endif %};\
{% if field.comment %} // {{ field.comment }} {% endif %}\
    {% endfor %}
}


"""

    ENUM_TEMPLATE = """\
enum {{ enum_name }} {\
    {% for value in values %}
    {{ value.name }} = {{ value.number }}\
{% if value.json_name %} [(redfish.resource.json_name) = { Name: "{{ value.json_name }}" }]{% endif %}; \
// {{ value.comment }}\
    {% endfor %}
}


"""

class JSONtoProto:
    def __init__(self, process_all=False):
        print("Loading schemas from", SCHEMA_LOCATION)
        self.schema_dict = self.build_latest_schemas()
        print(f"Loaded {len(self.schema_dict)} schemas from {SCHEMA_LOCATION}")
        print("Schemas loaded:")
        pprint(sorted(list(self.schema_dict.keys())))

        # Create output directory if it doesn't exist
        os.makedirs(PROTO_LOCATION, exist_ok=True)

        # Initialize structures to hold known Proto messages and enums
        self.create_proto_dict()

        # Load the starting schema and begin processing
        if process_all:
            print("Processing all schemas...")
            manual_schemas = ["odata", "Resource"]
            for schema_name in self.schema_dict:
                if schema_name in manual_schemas:
                    print(f"Skipping manual schema {schema_name}...")
                    continue

                print(f"Converting schema {schema_name} to proto...")
                self.convert_to_proto(schema_name)

            for schema_name in self.schema_dict:
                if schema_name in manual_schemas:
                    print(f"Skipping manual schema {schema_name}...")
                    continue

                print(f"Rendering proto for schema {schema_name}...")
                self.render_proto_file(schema_name)

        else:
            print("Processing single schema:", STARTING_SCHEMA)
            self.convert_to_proto(STARTING_SCHEMA)
            if STARTING_SCHEMA in self.proto_dict:
                self.render_proto_file(STARTING_SCHEMA)
            else:
                print("Schema not processed, aborting")

    def merge_schemas(self, version_list, unversioned_schema, schema_name):
        latest_version = version_list[-1]

        latest_version = latest_version["$ref"].split("#", 1)[0] # Trim off #/definitions/etc
        latest_version = os.path.basename(latest_version) # Trim off url components
        print(f"Found versioned schema file {latest_version}")

        # Load versioned schema for merging
        versioned_path = os.path.join(SCHEMA_LOCATION, latest_version)
        versioned_file = open(versioned_path, "r", encoding="utf-8")
        versioned_schema = json.load(versioned_file)
        versioned_file.close()

        # Merge versioned and unversioned schema
        if versioned_schema:
            schema_copy = unversioned_schema.copy()
            if schema_name:
                schema_copy["definitions"].pop(schema_name, None)

            schema_copy["definitions"].update(versioned_schema["definitions"])

            return schema_copy

        return unversioned_schema

    def build_latest_schemas(self):
        """
        Walk the input schema directory and look for unversioned schemas.
        For each unversioned schema, look through its definitions. If any of them
        reference a version edition of the schema, combine its definitions with the
        unversioned one.

        In other words:
        Combine the unversioned schema (which contains the base definitions) with the
        most recent schema (which contain the additional/revised definitions).
        """

        # These files require special handling
        exclude_list = ["Manifest.json", "odata-v4.json", "odata.4.0.0.json", "redfish-schema-v1.json", "redfish-schema.1.0.0.json", "redfish-payload-annotations-v1.json"]

        schema_files = os.listdir(SCHEMA_LOCATION)
        schema_dict = {}

        for schema in schema_files:
            if not schema.endswith(".json"):
                print(f"Skipping file {schema}, not json!")
                continue

            if schema in exclude_list:
                print(f"Skipping schema file {schema}, in exclude list")
                continue

            if schema.endswith("Collection.json"):
                print(f"Skipping schema file {schema}, is a collection")
                continue

            schema_name, schema_version = self.get_info_from_file_name(schema)
            if not schema_name:
                raise NotImplementedError("Failed to parse schema name from ", schema)


            if schema_version == (0, 0, 0):
                print(f"Found unversioned schema {schema}")

                schema_path = os.path.join(SCHEMA_LOCATION, schema)
                unversioned_file = open(schema_path, "r", encoding="utf-8")

                unversioned_schema = json.load(unversioned_file)
                unversioned_file.close()

                combined_schema = copy.deepcopy(unversioned_schema)

                # Go through each definition in the schema
                # Some schema definitions are actually a list of versioned schema refs
                # If that is the case, replace the unversioned definition with the definition
                # referenced in the most recent schema

                for definition_name in unversioned_schema["definitions"]:
                    definition_data = unversioned_schema["definitions"][definition_name]
                    if "anyOf" in definition_data:
                        anyList = definition_data["anyOf"]
                        # Might have a contender!
                        if all("$ref" in single for single in anyList):
                            # Every child has a $ref, probably a version list

                            # Get and parse the final ref
                            latest_version = anyList[-1]["$ref"]
                            if "http" not in latest_version:
                                # Probably a local link, like in Resource.
                                # Replace anyOf with $ref
                                combined_schema["definitions"][definition_name].pop("anyOf")
                                combined_schema["definitions"][definition_name]["$ref"] = latest_version
                                continue

                            latest_version = latest_version.split("#", 1)[0] # Trim off #/definitions/etc
                            latest_version = os.path.basename(latest_version) # Trim off url components
                            print(f"Found versioned schema file {latest_version}")

                            # Load versioned schema for merging
                            versioned_path = os.path.join(SCHEMA_LOCATION, latest_version)
                            versioned_file = open(versioned_path, "r", encoding="utf-8")
                            versioned_schema = json.load(versioned_file)
                            versioned_file.close()

                            # Merge ALL definitions from the versioned schema with unversioned schema
                            if versioned_schema and "definitions" in versioned_schema:
                                combined_schema["definitions"].update(versioned_schema["definitions"])

                        elif len(anyList) == 2 and ("Members" in anyList[-1].get("properties", None)):
                            # Assume first element is idRef, second is actual element
                            # This case appears in collections
                            # Promote the "real" definition values, discard the idRef and anyOf
                            combined_schema[definition_name].update(anyList[1])
                            combined_schema[definition_name].pop("anyOf")

                    else:
                        # Probably just a normal definition
                        pass
                schema_dict[schema_name] = combined_schema


        return schema_dict

    def get_info_from_file_name(self, file_name):
        """
        Extract the schema name and version from the file name.
        File names are defined in "Redfish Specification" document
        They look like ResourceName.v1_2_3.json
        """
        match = re.match(r'(.+)\.v(\d+)_(\d+)_(\d+)\.json', file_name)
        if match:
            schema_name = match.group(1)
            major = int(match.group(2))
            minor = int(match.group(3))
            errata = int(match.group(4))
            return schema_name, (major, minor, errata)
        # Check if unversioned json
        match_unversioned = re.match(r'(.+)\.json', file_name)
        if match_unversioned:
            schema_name = match_unversioned.group(1)
            return schema_name, (0, 0, 0)
        return None, None

    def create_proto_dict(self):
        self.proto_dict = {}

        # Add manual schemas that are not in schema_dict
        manual_schemas = ["odata", "Resource"]
        for schema in manual_schemas:
            self.proto_dict[schema] = {}
            self.proto_dict[schema]["imports"] = []
            self.proto_dict[schema]["enums"] = []
            self.proto_dict[schema]["services"] = []
            self.proto_dict[schema]["messages"] = []

        for schema in self.schema_dict:
            self.proto_dict[schema] = {}
            self.proto_dict[schema]["imports"] = []
            self.proto_dict[schema]["enums"] = []
            self.proto_dict[schema]["services"] = []
            self.proto_dict[schema]["messages"] = []

    def parse_schema_ref(self, current_schema, schema_link):
        """
        Convert a schema $ref reference to a Proto message name. Two cases:
        1. Local $ref field style (First char is #)
            - Looks like: "#/definitions/x"
            - Return [CurrentSchema, x]
        2. External $ref field style (has #, not as first character)
            - Looks like: http://redfish.dmtf.org/schemas/v1/ResourceName.v1_2_3.json#/definitions/x
            - Return [ResourceName, x]
        """
        if schema_link.startswith('#'):
            # Case 1: Local $ref - starts with #
            # Extract the definition name after /definitions/
            parts = schema_link.split('/')
            if len(parts) >= 3 and parts[1] == 'definitions':
                current_schema_base = os.path.basename(current_schema)
                if '.v' in current_schema_base:
                    current_schema_name = current_schema_base.split('.v')[0]
                else:
                    current_schema_name = current_schema_base.replace('.json', '')

                return [self.apply_substitutions(current_schema_name), self.apply_substitutions(parts[2])]
            return []

        # Case 2: External $ref - has # but not at start
        schema_part, fragment = schema_link.split('#', 1)
        schema_base = os.path.basename(schema_part)
        schema_name = schema_base.split('.v')[0] if '.v' in schema_base else schema_base.replace('.json', '')

        # Extract definition name from fragment
        parts = fragment.split('/')
        if len(parts) >= 3 and parts[1] == 'definitions':
            return [self.apply_substitutions(schema_name), self.apply_substitutions(parts[2])]
        return [self.apply_substitutions(schema_name)]

    def convert_schema_type_to_proto(self, schema_type):
        """
        Given a Redfish type, return the appropriate Protobuf equivalent
        Eg "integer" in Redfish maps to "int32" in protobuf
        """
        match schema_type:
            case "integer" | "int":
                return "int32"
            case "boolean":
                return "bool"
            case "number":
                return "float"
            case _:
                if type(schema_type) == list:
                    return self.convert_schema_type_to_proto(schema_type[0])
                return schema_type

    def apply_substitutions(self, to_replace):
        """
        Given a string with characters that aren't valid for protobuf
        definitions, replace them with underscores.
        Eg: odata.context -> odata_context
        """
        substitution_dict = {
            "odata-v4": "odata",
            "@": "_",
            "-": "_",
            "#": "",
            " ": "_",
            "/": "_",
            ":": "_",
            "+": "Plus"
        }

        new_string = to_replace
        for old, new in substitution_dict.items():
            new_string = new_string.replace(old, new)
        return new_string

    def reformat_odata_property(self, to_reformat, as_field_name=False):
        """
        Given an odata property name, reformat it to comply with protobuf spec.

        Args:
            to_reformat: The odata property name (e.g., "@odata.context", "idRef")
            as_field_name: If True, return lowercase field name (e.g., "odatacontext")
                          If False, return capitalized type name (e.g., "Context")

        Returns:
            For field names: "odatacontext", "odataid", "odatatype", "odataetag"
            For type names: "Context", "IdRef", "Type", "Etag", etc.
        """
        # Remove the @ symbol and split by dot
        parts = to_reformat.replace("@", "").split(".")

        # Handle single-part odata references (e.g., "idRef", "context")
        # Check if it's an odata type even without the "odata." prefix
        if len(parts) == 1:
            normalized = parts[0].lower()
            # Map of odata type names (case-insensitive)
            odata_type_map = {
                "id": "IdRef",
                "idref": "IdRef",
                "context": "Context",
                "type": "Type",
                "etag": "Etag",
                "count": "Count",
                "nextlink": "NextLink",
            }
            if normalized in odata_type_map:
                if as_field_name:
                    return f"odata{normalized}"
                else:
                    return odata_type_map[normalized]
            # Not an odata type, capitalize normally
            return parts[0] if not as_field_name else parts[0].lower()

        # Handle multi-part names (e.g., "odata.context", "@odata.id")
        if len(parts) >= 2 and parts[0].lower() == "odata":
            # Normalize to lowercase for comparison
            property_name = parts[-1].lower()

            if as_field_name:
                # For field names, use lowercase concatenation
                # @odata.context -> odatacontext
                # @odata.id -> odataid
                return f"odata{property_name}"
            else:
                # For type names, map to proto message types
                odata_type_map = {
                    "id": "IdRef",
                    "idref": "IdRef",
                    "context": "Context",
                    "type": "Type",
                    "etag": "Etag",
                    "count": "Count",
                    "nextlink": "NextLink",
                }
                return odata_type_map.get(property_name, parts[-1].capitalize())
        else:
            # Fallback: capitalize each part and join
            reformatted = "".join(part.capitalize() for part in parts)
            return reformatted

    def convert_to_proto(self, schema_name):
        """
        Meat and potatoes of the conversion process.
        Given a schema $id, write a .proto file with the corresponding messages and enums.

        This function will recursively process all definitions in the schema,
        resolving references to other schemas and creating Proto messages and enums.
        """

        # Make sure schema exists
        if not schema_name in self.schema_dict:
            print(f"Schema {schema_name} not found in loaded schemas.")
            return

        schema = self.schema_dict[schema_name]

        # Loop through each definition
        for definition_name in schema["definitions"]:
            definition_data = schema["definitions"][definition_name]
            print(f"Processing definition {definition_name} in schema {schema_name}")

            definitions_to_skip = ["Actions", "OemActions", "Item", "ItemOrCollection", "ImportedShare"]
            if definition_name in definitions_to_skip:
                print(f"Skipping definition {definition_name} in schema {schema_name}")
                continue

            if ("Collection" in definition_name) and ("anyOf" in definition_data) and ("$ref" in definition_data["anyOf"][0]) and (len(definition_data["anyOf"]) == 2):
                # Known case for collection definitions, promote "real" definition for processing
                print(f"Promoting collection definition for definition {definition_name} in schema {schema_name}")
                temp = definition_data["anyOf"][1]
                definition_data = temp

            # Definitions can be either an "object" or "enum"
            if "enum" in definition_data:
                # Map list in json schema to proto enum
                if definition_data["type"] != "string":
                    raise NotImplementedError("Non-string enum not supported")
                protoFilePath = f"{schema_name}/enums/{definition_name}"
                enum = (definition_name, [], protoFilePath)

                # Insert an "unspecified" option as the first option (0)
                # This is to conform with the language guide and preserves the
                # default not being a specific option
                enum[1].append(("UNSPECIFIED", "Unspecified enum value. Ensures option 0 is a safe default."))

                for i in range(len(definition_data["enum"])):
                    enum[1].append((self.apply_substitutions(definition_data["enum"][i]), definition_data["enumDescriptions"][definition_data["enum"][i]]))

                self.proto_dict[schema_name]["enums"].append(enum)

            # Must be an object definition, process into a protobuf compatible message
            elif "properties" in definition_data:
                # Each property corresponds to one field in a protobuf message
                protoFilePath = f"{schema_name}/messages/{definition_name}"
                message = (definition_name, [], protoFilePath)

                for property_name in definition_data["properties"]:
                    original_property_name = property_name
                    # print(f"Processing property {property_name} in definition {definition_name} from schema {schema_name}")
                    property_data = definition_data["properties"][property_name]

                    # Begin property pre-processing

                    properties_to_skip = ["Oem", "Actions"]
                    properties_to_wildcard_skip = ["odata.count"]
                    if property_name in properties_to_skip or any(item in property_name for item in properties_to_wildcard_skip):
                        print(f"Skipping property {property_name}")
                        continue

                    if "odata" in property_name:
                        # if schema_name != "odata":
                        #     print(f"Skipping odata property {property_name}")
                        #     continue
                        reformatted = self.reformat_odata_property(property_name, as_field_name=True)
                        # print(f"Reformatted odata property {property_name} to {reformatted}")
                        property_name = reformatted

                    if "anyOf" in property_data:
                        if "type" not in property_data["anyOf"][1] or property_data["anyOf"][1]["type"] != "null":
                            raise NotImplementedError("Ran into case where anyOf doesn't represent nullable!")

                        # "anyOf" is used for nullable properties
                        # All properties are nullable in protobuf, promote first option
                        print(f"Encountered nullable property {property_name} in definition {definition_name} from schema {schema_name}")
                        # Below is written to handle any names, but should be a "$ref" dict and a "type" dict
                        first_option = next(iter(property_data["anyOf"][0]))
                        property_data[first_option] = property_data["anyOf"][0][first_option]
                        property_data.pop("anyOf")


                    # End property pre-processing

                    description = "" if "description" not in property_data else property_data["description"]
                    is_array = property_data.get("type", None) == "array"
                    working_property = ["", property_name, description, original_property_name, is_array]

                    # Below is logic to determine the appropriate type
                    proto_compatible_type = None
                    ref = None

                    if not is_array and "$ref" in property_data:
                        # Case where property is just a type
                        ref = property_data["$ref"]
                    elif not is_array and "anyOf" in property_data:
                        # Case where property is nullable type
                        key = next(iter(property_data["anyOf"][0]))
                        ref = property_data["items"]["anyOf"][0][key]

                    elif is_array and "items" in property_data:
                        # Cases where property is array

                        if "$ref" in property_data["items"]:
                            # Case where items in array are a simple type
                            ref = property_data["items"]["$ref"]

                        elif "anyOf" in property_data["items"]:
                            # Case where items in array are schema types or nullable
                            key = next(iter(property_data["items"]["anyOf"][0]))
                            ref = property_data["items"]["anyOf"][0][key]

                        elif "type" in property_data["items"]:
                            # Case where items in array are standard types (string, bool, etc)
                            proto_compatible_type = self.convert_schema_type_to_proto(property_data["items"]["type"])

                        else:
                            # Unknown array case
                            raise NotImplementedError(f"Unknown array case in property {property_name} in definition {definition_name} from schema {schema_name}")

                    elif "type" in property_data:
                        # Presumably this is a property with a standard type (string, bool, etc)
                        proto_compatible_type = self.convert_schema_type_to_proto(property_data["type"])

                    else:
                        # Unknown case
                        raise NotImplementedError(f"Unknown property case in property {property_name} in definition {definition_name} from schema {schema_name}")

                    if ref:
                        link = self.parse_schema_ref(schema_name, ref)
                        # Above returns tuple (base_schema, definition_name)

                        # Convert schema names to lowercase for package references
                        base_lower = link[0].lower()
                        schema_lower = schema_name.lower()

                        if base_lower == "odata":
                            # Special case odata reference - use lowercase package
                            odata_type = self.reformat_odata_property(link[1])
                            working_property[0] += f"redfish.odata.{odata_type}"

                        # Definition of Links are always IdRefs, avoid circular import
                        elif definition_name == "Links":
                            working_property[0] += "redfish.odata.IdRef"

                        # If base is current schema, make local reference (no package prefix)
                        elif base_lower == schema_lower:
                            working_property[0] += f"{link[1]}"

                        elif base_lower == link[1].lower():
                            # Base and definition are same, but not the current schema
                            # Case external ref from different schema, WILL BE an IdRef
                            working_property[0] += "redfish.odata.IdRef"

                        elif base_lower != link[1].lower():
                            # Base and definition are different, not defined in this schema
                            # Referencing a definition/enum from another schema
                            # Reference its type explicitly with lowercase package, NOT an IdRef

                            # Ensure we have this schema defined:
                            if link[0] in self.proto_dict:
                                foreign_package = self.schema_to_package_name(link[0])
                                working_property[0] += f"redfish.{foreign_package}.{link[1]}"
                            else:
                                print(f"Warning! Falling back to IdRef for unknown schema {link[0]} on property {property_name} in definition {definition_name} from schema {schema_name}")
                                working_property[0] += "redfish.odata.IdRef"

                        else:
                            raise NotImplementedError(f"Ran into unknown case processing ref for schema {schema_name}: {ref}")

                        working_property[2] += f" {link}"
                    elif proto_compatible_type:
                        working_property[0] += proto_compatible_type

                    # print(f"Parsed property type {working_property[0]} from property {property_name} in definition {definition_name} from schema {schema_name}")
                    message[1].append(working_property)

                self.proto_dict[schema_name]["messages"].append(message)

            # If the definition wasn't an enum and doesn't have properties, it is likely a "simple" type (like in odata)
            elif "type" in definition_data:
                # Create a message with a single field of the same type
                proto_compatible_type = self.convert_schema_type_to_proto(definition_data["type"])
                description = "" if "description" not in definition_data else definition_data["description"]
                message = (definition_name, [(proto_compatible_type, definition_name, description, definition_name, False)])
                self.proto_dict[schema_name]["messages"].append(message)

            else:
                raise NotImplementedError(f"Skipping definition {definition_name} in schema {schema_name}: no properties or type found")

    def title_to_snake(self, string_input):
        # NOT AN EXTENSIVE LIST!
        # Not in any particular order
        keep_list = ["HTTP", "ID", "URL", "PATCH", "POST", "NVMe", "UUID",
                     "OEM", "PCIe", "MFA", "LDAP", "TACACSplus", "SSH", "OAuth",
                     "URI", "ARP", "NDP", "IP", "VLAN", "CIDR", "MTU", "TCP",
                     "BGP", "DHCP", "MED", "TTL", "BFD", "CID", "SID", "DNS"
                     "NTP", "MAC", "SNMP", "IANA", "ISO", "SKU", "AND", "OR",
                     "USB", "HDMI", "SATA", "AC", "DC", "IPASS", "RJ45", "SCSI",
                     "SFP", "SAS", "ICI", "CDFP", "PEM", "PEMChain", "PKCS7",
                     "OCSP", "BIOS", "SPDM", "CSR", "OK", "LED", "GPS", "UNSPECIFIED"]

        pattern = "|".join(map(re.escape, keep_list))

        def keep_match(m):
            # Just capitalize once so it won't get split further
            return m.group(0).capitalize()

        # Replace all "keep_list" items so they're not turned into multiple underscores
        temp_string = re.sub(pattern, keep_match, string_input)

        return "".join("_" + c.lower() if c.isupper() else c for c in (temp_string[0].lower() + temp_string[1:]))

    def schema_to_package_name(self, schema_name):
        """
        Convert schema name to lowercase package name.
        Example: AccelerationFunction -> acceleration_function
        """
        return self.title_to_snake(schema_name).lower()

    def schema_to_dir_name(self, schema_name):
        """
        Convert schema name to directory name (same as package).
        Example: AccelerationFunction -> acceleration_function
        """
        return self.schema_to_package_name(schema_name)

    def schema_to_file_name(self, schema_name):
        """
        Convert schema name to file name.
        Example: AccelerationFunction -> acceleration_function
        """
        return self.schema_to_package_name(schema_name)

    def render_proto_file(self, schema_name):
        # Create directory: output/redfish/{schema}/
        schema_dir_name = self.schema_to_dir_name(schema_name)
        schema_dir = os.path.join(PROTO_LOCATION, "redfish", schema_dir_name)
        os.makedirs(schema_dir, exist_ok=True)

        def generate_imports(needed_imports):
            """Generate import statements from set of import paths."""
            if not needed_imports:
                return ""
            imports = sorted(needed_imports)
            return "\n".join(f'import "{imp}";' for imp in imports) + "\n\n"

        def common_header():
            package_name = self.schema_to_package_name(schema_name)
            return (
                'syntax = "proto3";\n'
                f'package redfish.{package_name};\n\n'
            )

        # Generate consolidated enums file if schema has enums
        if self.proto_dict[schema_name]["enums"]:
            enum_file_name = f"{self.schema_to_file_name(schema_name)}_enums.proto"
            enum_file_path = os.path.join(schema_dir, enum_file_name)

            # Track imports needed for enums
            enum_imports = set()
            # Always import resource.proto for json_name extension
            enum_imports.add("redfish/resource/resource.proto")

            with open(enum_file_path, "w", encoding="utf-8") as ef:
                ef.write(common_header())
                ef.write(generate_imports(enum_imports))
                ef.write("// Enum Definitions\n\n")

                for enum in self.proto_dict[schema_name]["enums"]:
                    values = []
                    for i, field in enumerate(enum[1]):
                        name = self.title_to_snake(enum[0]).upper() + "_" + self.title_to_snake(field[0]).upper()
                        enum_json_name = field[0]
                        values.append({"name": name, "comment": field[1], "json_name": enum_json_name, "number": i})

                    rendered_enum = Template(ProtoMessageTemplates.ENUM_TEMPLATE).render(
                        enum_name=enum[0], values=values
                    )
                    ef.write(rendered_enum)

        # Generate consolidated messages file
        messages_file_name = f"{self.schema_to_file_name(schema_name)}.proto"
        messages_file_path = os.path.join(schema_dir, messages_file_name)

        # Track imports needed for messages
        message_imports = set()

        # Import enum file if it exists
        if self.proto_dict[schema_name]["enums"]:
            enum_file = f"redfish/{self.schema_to_dir_name(schema_name)}/{self.schema_to_file_name(schema_name)}_enums.proto"
            message_imports.add(enum_file)

        # Collect all messages and enums for reference checking
        all_local_msgs = {m[0] for m in self.proto_dict[schema_name]["messages"]}
        all_local_enums = {m[0] for m in self.proto_dict[schema_name]["enums"]}

        # Analyze imports needed
        for message in self.proto_dict[schema_name]["messages"]:
            for field in message[1]:
                field_type = field[0]

                # Check for odata types (format: redfish.odata.Type)
                if field_type.startswith("redfish.odata."):
                    message_imports.add("redfish/odata/odata.proto")

                # Check for resource types (format: redfish.resource.Type)
                elif field_type.startswith("redfish.resource."):
                    message_imports.add("redfish/resource/resource.proto")

                # Check for cross-schema references (format: redfish.{package}.{Type})
                elif field_type.startswith("redfish.") and "." in field_type[8:]:
                    parts = field_type.split(".")
                    foreign_package = parts[1]
                    foreign_type = parts[2] if len(parts) > 2 else None

                    # Don't import self, odata, or resource
                    if foreign_package.lower() not in [self.schema_to_package_name(schema_name).lower(), "odata", "resource"]:
                        # Convert package name to schema name for lookup
                        # We need to find the schema that matches this package
                        # For now, check if there's a matching schema in proto_dict
                        foreign_schema = None
                        for schema in self.proto_dict.keys():
                            if self.schema_to_package_name(schema) == foreign_package:
                                foreign_schema = schema
                                break

                        if foreign_schema:
                            foreign_dir = self.schema_to_dir_name(foreign_schema)
                            foreign_file = self.schema_to_file_name(foreign_schema)

                            # Check if referenced type is an enum or message
                            is_enum = False
                            if foreign_type:
                                foreign_enums = {e[0] for e in self.proto_dict[foreign_schema]["enums"]}
                                is_enum = foreign_type in foreign_enums

                            # Import enum file for enums, message file for messages
                            if is_enum:
                                message_imports.add(f"redfish/{foreign_dir}/{foreign_file}_enums.proto")
                            else:
                                message_imports.add(f"redfish/{foreign_dir}/{foreign_file}.proto")

        # Write messages file
        with open(messages_file_path, "w", encoding="utf-8") as mf:
            mf.write(common_header())
            mf.write(generate_imports(message_imports))
            mf.write("// Message Definitions\n\n")

            for message in self.proto_dict[schema_name]["messages"]:
                values = []
                for i, field in enumerate(message[1]):
                    field_name = self.title_to_snake(field[1])
                    values.append({
                        "type": field[0],
                        "name": field_name,
                        "json_name": field[3],
                        "comment": field[2],
                        "number": i + 1,
                        "repeated": field[4]
                    })

                rendered_message = Template(ProtoMessageTemplates.MESSAGE_TEMPLATE).render(
                    message_name=message[0], fields=values
                )
                mf.write(rendered_message)

        # Generate service file if schema has main resource
        messageparts = [m[0] for m in self.proto_dict[schema_name]["messages"]]
        if schema_name in messageparts:
            service_file_name = f"{self.schema_to_file_name(schema_name)}_service.proto"
            service_file_path = os.path.join(schema_dir, service_file_name)

            with open(service_file_path, "w", encoding="utf-8") as svc:
                svc.write(common_header())

                # Import the main message file and odata
                msg_file = f"redfish/{self.schema_to_dir_name(schema_name)}/{self.schema_to_file_name(schema_name)}.proto"
                svc.write(f'import "{msg_file}";\n')
                svc.write('import "redfish/odata/odata.proto";\n\n')

                # Service definition
                get_rpc = {
                    "name": f"Get{schema_name}",
                    "requestType": f"Get{schema_name}Request",
                    "responseType": f"Get{schema_name}Response"
                }
                rendered_service = Template(ProtoMessageTemplates.SERVICE_TEMPLATE).render(
                    service_name=f"{schema_name}ProtoService", rpcs=[get_rpc]
                )
                svc.write("// Service Definition\n")
                svc.write(rendered_service)
                rendered_resource = Template(ProtoMessageTemplates.GET_RESOURCE_TEMPLATE).render(schema_name=schema_name)
                svc.write(rendered_resource)

if __name__ == "__main__":
    # Get the name if provided:
    arg_list = sys.argv[1:]
    if len(arg_list) >= 1 and arg_list[0] != "":
        STARTING_SCHEMA = arg_list[0]
        JSONtoProto(process_all=False)
    elif len(arg_list) == 0:
        # No specific schema, do all
        JSONtoProto(process_all=True)

    # Create an instance of JSONtoProto to load schemas

    # Example usage: print the loaded schema names
    # print("Loaded schemas:", list(json_to_proto.schema_dict.keys()))

    # Further processing can be done here, such as generating proto messages and enums
    # json_to_proto.loadProtoMessagesAndEnums()  # Uncomment to process further
