from fastapi.routing import APIRouter

random_router = APIRouter()


def fake_answer_to_everything_ml_model(x: float):
    return x * 42


ml_models = {}

@random_router.get("/predict")
async def predict(x: float):
    result = ml_models["answer_to_everything"](x)
    return {"result": result}
