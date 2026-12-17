import joblib
import sklearn
from drillx.application.analytics.lithology import FEATURES

class RandomForestEvidence:
    def __init__(self, model, features=FEATURES): self.model=model; self.features=tuple(features)
    def scores(self,values):
        return dict(zip(self.model.classes_.tolist(),self.model.predict_proba([[values[k] for k in self.features]])[0].tolist()))
    @classmethod
    def load(cls,path):
        # Only load trusted locally generated artifacts; joblib can execute code.
        bundle=joblib.load(path)
        if not set(bundle["features"]) <= set(FEATURES) or bundle['sklearn']!=sklearn.__version__:
            raise ValueError('Incompatible model schema or sklearn version; retrain')
        return cls(bundle["model"],bundle["features"])
