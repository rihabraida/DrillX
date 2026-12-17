class FactoryRegistry:
    def __init__(self):
        self._factories = {}
    def register(self, name, factory):
        if name in self._factories:
            raise ValueError(f"Already registered: {name}")
        self._factories[name] = factory
    def create(self, name, **kwargs):
        return self._factories[name](**kwargs)
