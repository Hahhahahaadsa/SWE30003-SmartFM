"""The persistence layer: the `Repository[T]` abstraction, its JSON implementation, the seed loader.

Depends on `domain` and `core`. Nothing in `domain` may depend on this package -- that direction is
what Dependency Inversion buys here, and it is why swapping JSON for a database would touch only
this folder and one line of the composition root.
"""
