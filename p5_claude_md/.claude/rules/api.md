---
paths:
  - "src/api/**/*.py"
  - "src/routes/**/*.py"
---

# API Conventions

All endpoints return: {success: true, data: ...} or {success: false, error: ...}
Validate request body with Pydantic before any business logic.
Use proper HTTP status codes: 200, 201, 400, 404, 500.
Never expose internal error messages to the API response.
