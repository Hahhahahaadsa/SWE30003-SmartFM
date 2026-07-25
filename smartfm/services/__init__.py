"""The application layer: the Singleton composition root and the four use-case controllers.

One controller per cohesive use-case group, coordinated by `SmartFMSystem` -- the structure
Assignment 2 established (GRASP Controller, no god controller), preserved unchanged.

Controllers orchestrate multi-aggregate workflows and are the only place that both mutates entities
and saves them. Entities themselves never touch a repository (docs/DECISIONS.md DD-04).
"""
