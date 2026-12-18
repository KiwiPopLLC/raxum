# Raxum

Raxum is a planned web framework for [Rattle](https://github.com/anthropics/rattle). It will use [Rokio](https://github.com/KiwiPopLLC/rokio) to run asynchronous request handlers.

**Status** — Design stage. No implementation has been released.

## First milestone

Serve a local HTTP endpoint for `GET /hello/{name}`. Pass the path parameter to a handler and return a JSON greeting using [Ravel JSON](https://github.com/KiwiPopLLC/ravel-json). Test that an unknown path produces a 404 and an unsupported method produces a 405.
