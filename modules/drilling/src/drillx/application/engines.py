class MaintenanceEngine:
    def __init__(self, strategies):
        self.strategies = tuple(strategies)
    def analyze(self, context):
        return [item for strategy in self.strategies for item in strategy.analyze(context)]

class AlertEngine:
    def __init__(self, rules):
        self.rules = tuple(rules)
    def evaluate(self, context):
        return [item for rule in self.rules for item in rule.evaluate(context)]

class AnomalyProcessor:
    requires = frozenset({"measurement"})
    provides = frozenset({"anomaly"})
    def __init__(self, detector):
        self.detector = detector
    def process(self, context):
        context.results["anomaly"] = self.detector.detect(context)
        return context
