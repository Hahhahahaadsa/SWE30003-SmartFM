"""The presentation layer: one Flask blueprint per business area.

Blueprints are thin. A route handler reads the request, coerces input through `Validator`, calls one
controller method, and renders a template. Business logic in a route handler is a defect -- it
belongs in the controller, where it can be tested without an HTTP request.

This is A2's GRASP Controller extended outward to a web boundary, not a replacement for it: the
blueprint translates HTTP, the controller owns the workflow.
"""
