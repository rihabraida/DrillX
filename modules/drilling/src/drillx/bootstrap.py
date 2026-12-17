import json
from pathlib import Path
from drillx.domain.parameter import ParameterDefinition, ParameterRegistry
from drillx.application.pipeline import ProcessingPipeline
from drillx.application.use_cases import ProcessMeasurement
from drillx.infrastructure.repository import InMemoryRepository
from drillx.infrastructure.event_bus import EventBus

def load_parameters(path: Path):
    definitions = json.loads(path.read_text())
    return ParameterRegistry(ParameterDefinition(**{**d, "aliases": tuple(d.get("aliases", ()))}) for d in definitions)

def build_application(config_dir: Path, processors=(), repository=None, publisher=None):
    return ProcessMeasurement(ProcessingPipeline(processors), repository if repository is not None else InMemoryRepository(), publisher if publisher is not None else EventBus(), load_parameters(config_dir / "parameters.json"))

def build_analytics_application(config_dir: Path, repository=None, publisher=None, *, include_lithology=False):
    from drillx.domain.machine import MachineConfiguration
    from drillx.application.analytics.features import FeatureEngineeringProcessor
    from drillx.application.analytics.hardness import MechanicalSpecificEnergyEstimator, HardnessProcessor
    repo = repository if repository is not None else InMemoryRepository()
    machine = MachineConfiguration(**json.loads((config_dir/'machine.json').read_text()))
    settings = json.loads((config_dir/'hardness.json').read_text())
    processors = [FeatureEngineeringProcessor(repo, settings['window_m']), HardnessProcessor(MechanicalSpecificEnergyEstimator(machine, settings['thresholds'], settings['labels']))]
    if include_lithology:
        from drillx.application.analytics.lithology import SignatureMatcher, HybridLithologyClassifier, LithologyProcessor
        from drillx.infrastructure.ml.lithology import RandomForestEvidence
        cfg = json.loads((config_dir / "lithology.json").read_text())
        matcher = SignatureMatcher(cfg.pop("signatures"))
        model = RandomForestEvidence.load(config_dir.parent / "models/lithology.joblib")
        processors.append(LithologyProcessor(HybridLithologyClassifier(matcher, model, **cfg)))
    return build_application(config_dir, processors, repo, publisher)

def build_monitoring_application(config_dir, repository=None, publisher=None):
    import joblib
    from drillx.application.engines import AnomalyProcessor, AlertEngine, MaintenanceEngine
    from drillx.application.analytics.monitoring import HardnessChangeDetector, ChangeProcessor, LimitRule, AnalyticalRule, AlertProcessor, SensorMaintenance, MaintenanceProcessor
    app=build_analytics_application(config_dir,repository,publisher,include_lithology=True)
    cfg=json.loads((config_dir/'monitoring.json').read_text()); processors=list(app.pipeline.processors)
    detector=joblib.load(config_dir.parent/'models/anomaly.joblib')
    processors.extend([AnomalyProcessor(detector),ChangeProcessor(HardnessChangeDetector(app.repository,processors[1].estimator,**cfg['change'])),AlertProcessor(AlertEngine([LimitRule(cfg['limits']),AnalyticalRule()])),MaintenanceProcessor(MaintenanceEngine([SensorMaintenance(k,v) for k,v in cfg['maintenance'].items()]))])
    app.pipeline=ProcessingPipeline(processors); return app
