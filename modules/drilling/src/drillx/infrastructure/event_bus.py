class EventBus:
    def __init__(self):
        self._subscribers = {}
    def subscribe(self, kind, handler):
        self._subscribers.setdefault(kind, []).append(handler)
    def publish(self, event):
        errors = []
        for handler in tuple(self._subscribers.get(event.kind, ())):
            try:
                handler(event)
            except Exception as error:
                errors.append(error)
        return tuple(errors)
