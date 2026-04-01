from datetime import date


def global_context(request):
    """Make commonly needed values available in every template."""
    return {
        'today': date.today(),
    }
