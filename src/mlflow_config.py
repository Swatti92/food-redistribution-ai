import mlflow

def setup_mlflow(experiment_name="FoodRedistribution_Project"):
    mlflow.set_experiment(experiment_name)
    return mlflow