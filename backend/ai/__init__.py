"""Praharī AI layer: template-first assistant + grounding + optional LLM.

Default OFF (``settings.enable_llm``) -> deterministic template answers that
trace every number to ``AppCtx`` data. The optional LLM path streams via an
OpenAI-compatible gateway (LiteLLM) but is gated and never required.
"""
