from fastapi.routing import APIRoute


def use_route_name_as_operation_id(route: APIRoute) -> str:
    return route.name
