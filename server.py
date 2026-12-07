import strawberry
from fastapi import FastAPI
from strawberry.fastapi import GraphQLRouter
from resolvers import Query, Mutation

schema = strawberry.Schema(query=Query, mutation=Mutation)
graphql_app = GraphQLRouter(schema)

app = FastAPI(
    title = "Sistema Financiero", 
    description="Sistema Financiero para la gestión de sucursales y transacciones",
    version="1.0.0")

app.include_router(graphql_app, prefix="/graphql")