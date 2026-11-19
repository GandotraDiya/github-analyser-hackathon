"""Configurable hackathon evaluation on top of the V1 metric pipeline."""

from app.evaluation.categories import CATEGORIES, category_catalogue, metrics_for_categories

__all__ = ["CATEGORIES", "category_catalogue", "metrics_for_categories"]
