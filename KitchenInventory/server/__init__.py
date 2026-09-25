from fastapi import FastAPI
from .inventory_routes import inventory_router
from .recipe_book_routes import recipe_book_router
from .random_routes import fake_answer_to_everything_ml_model, ml_models, random_router
from ..core.category_database import foods

from contextlib import asynccontextmanager


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Load the ML model
    ml_models["answer_to_everything"] = fake_answer_to_everything_ml_model
    print("Starting")
    yield
    # Clean up the ML models and release the resources
    print("clearing")
    ml_models.clear()



app = FastAPI(lifespan=lifespan)


app.include_router(inventory_router, prefix="/v1/inventory", tags=["inventory"])
app.include_router(recipe_book_router, prefix="/v1/recipe-book", tags=["recipe-book"])
app.include_router(random_router, prefix="/v1/random", tags=["random"])

# TODO: List commands that this app can do
@app.get("/")
async def root():
    return {"message": "Welcome to The server!"}

@app.get("/foods")
async def get_foods():
    return {
        "foods": foods()
    }

# recipe_book: RecipeBook = None