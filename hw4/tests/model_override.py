from hw4.api import get_model


def override_model(app, factory):
    """Replace only model access; normal sessions, budgets and approvals stay active."""
    async def controlled(provider, settings):
        return factory(provider)

    app.dependency_overrides[get_model] = controlled
