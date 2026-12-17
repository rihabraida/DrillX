from dataclasses import dataclass
from typing import Mapping

@dataclass(frozen=True)
class ParameterDefinition:
    id: str
    label: str
    unit: str
    aliases: tuple[str, ...] = ()
    required: bool = True
    precision: int = 2
    visualization: str = "line"
    data_type: str = "float"
    category: str = "operational"

class ParameterRegistry:
    def __init__(self, definitions):
        self._definitions = {}
        self._aliases = {}
        for definition in definitions:
            self.register(definition)

    def register(self, definition: ParameterDefinition):
        names = (definition.id, *definition.aliases)
        if not definition.id or definition.data_type != "float" or definition.precision < 0:
            raise ValueError("Invalid parameter definition")
        if len(set(names)) != len(names) or any(n in self._aliases for n in names):
            raise ValueError("Duplicate parameter or alias")
        self._definitions[definition.id] = definition
        self._aliases.update({n: definition.id for n in names})

    def definitions(self):
        return tuple(self._definitions.values())

    def normalize(self, values: Mapping):
        result = {}
        for name, value in values.items():
            if name not in self._aliases:
                raise ValueError(f"Unregistered parameter: {name}")
            key = self._aliases[name]
            if key in result:
                raise ValueError(f"Duplicate input: {key}")
            result[key] = value
        return result

    def missing(self, values: Mapping):
        return tuple(d.id for d in self.definitions() if d.required and values.get(d.id) is None)
