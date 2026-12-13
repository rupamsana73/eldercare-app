"""Business logic for Medigurdian.

Views stay thin: they validate input with forms, call a service function, and
render.  Everything that mutates medication state, generates dose records, or
sends notifications lives here so it can be unit tested directly.
"""

from . import audit, care, dashboard, doses, health, notifications  # noqa: F401
