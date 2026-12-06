"""Discovery still runs; publishing equivalent catalogue metadata preserves its existing owner graph."""
from dataclasses import replace
from pathlib import Path


def test_equal_catalog_keeps_published_graph_and_real_change_publishes(monkeypatch):
    from ui import widget_theme_catalog as catalogs

    original = catalogs.get_current_widget_theme_catalog()
    monkeypatch.setattr(catalogs, "_current_widget_theme_catalog", original)
    discovered = replace(original, entries=tuple(replace(entry, theme=replace(
        entry.theme, colors={role: replace(color) for role, color in entry.theme.colors.items()}))
        for entry in original.entries))
    assert discovered is not original and discovered == original
    catalogs.set_current_widget_theme_catalog(discovered)
    assert catalogs.get_current_widget_theme_catalog() is original
    changed = replace(discovered, issues=(*discovered.issues,
        catalogs.WidgetThemeCatalogIssue(source_path=Path("changed.srwtheme"), error="changed")))
    catalogs.set_current_widget_theme_catalog(changed)
    assert catalogs.get_current_widget_theme_catalog() is changed
