#!/usr/bin/env python3
"""Forky-only Home navigation: never apply an invisible app filter."""
MARK = '# TABLETOS_FORKY_HOME_075'


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Home navigation source anchor mismatch: ' + repr(old[:180]))
    return text.replace(old, new, 1)


def launcher_overlay(text):
    if MARK in text:
        if 'window.modern_search_button=search_button' not in text:
            raise ValueError('Incomplete Home navigation overlay')
        compile(text, 'forky-home', 'exec')
        return text
    text = once(text,
        "        else: search.set_text(''); category.set_active(0)\n    search_button.connect('toggled', toggle_search)",
        "        else: search.set_text(''); category.set_active(0)\n        grid.invalidate_filter()\n    search_button.connect('toggled', toggle_search)")
    text = once(text,
        "    def matches(child, *_): return modern_match(MODERN_BY_ID[child.get_child().modern_id], search.get_text(), category.get_active_text() or 'Wszystkie')",
        "    " + MARK + "\n"
        "    def matches(child, *_):\n"
        "        if not search_button.get_active():return True\n"
        "        return modern_match(MODERN_BY_ID[child.get_child().modern_id], search.get_text(), category.get_active_text() or 'Wszystkie')")
    # Both drag-update (claim) and drag-end (change category) use this gate.
    # Normal horizontal swipes must not be captured by the category gesture.
    text = once(text,
        "    def category_gesture(gesture):\n        ok,x,y=gesture.get_start_point()\n        return ok and x < grid.get_allocated_width()-65",
        "    def category_gesture(gesture):\n        if not search_button.get_active():return False\n        ok,x,y=gesture.get_start_point()\n        return ok and x < grid.get_allocated_width()-65")
    text = once(text,
        "    window.modern_widgets = (grid, dock, chooser, cache, search, category, css_errors, rings)",
        "    window.modern_search_button=search_button\n"
        "    window.modern_widgets = (grid, dock, chooser, cache, search, category, css_errors, rings)")
    # Extend the real GTK smoke checks. The old smoke test changed the hidden
    # search field directly; now it must explicitly open the search panel.
    text = once(text,
        "        search.set_text('Netflix'); grid.invalidate_filter()\n"
        "        assert sum(c.get_child_visible() for c in grid.get_children()) == 1\n"
        "        search.set_text(''); grid.invalidate_filter()\n"
        "        assert sum(c.get_child_visible() for c in grid.get_children()) == 27",
        "        search_button=window.modern_search_button\n"
        "        total=len(grid.get_children())\n"
        "        visible=lambda:sum(c.get_child_visible() for c in grid.get_children())\n"
        "        assert not search_button.get_active() and visible()==total\n"
        "        category.set_active(2);search.set_text('Netflix');grid.invalidate_filter()\n"
        "        assert visible()==total, 'Hidden filters must not hide Home icons'\n"
        "        search_button.set_active(True)\n"
        "        category.set_active(0);search.set_text('Netflix');grid.invalidate_filter()\n"
        "        assert visible()==1\n"
        "        search.set_text('');category.set_active(2);grid.invalidate_filter()\n"
        "        assert 0<visible()<total\n"
        "        search_button.set_active(False);grid.invalidate_filter()\n"
        "        assert category.get_active()==0 and search.get_text()=='' and visible()==total\n"
        "        print('PASS: hidden filters never hide Home icons; visible search and categories work')")
    compile(text, 'forky-home-launcher', 'exec')
    return text
