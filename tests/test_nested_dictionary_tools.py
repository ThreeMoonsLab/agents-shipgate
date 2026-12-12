"""A literal tool map may return its own directly defined functions."""

from __future__ import annotations

import pytest

from tests.test_builder_bindings import _files, _read
from tests.test_imported_tool_bindings import _write


def _grouped(framework, selection="groups['calendar'] + groups['email']"):
    files = _files(framework, "from factory import make_tools\ngroups = make_tools(runtime())\na = build(" + selection + ")\n")
    decorator = "    @function_tool\n" if framework == "sdk" else ""
    files["factory.py"] = (
        ("from agents import function_tool\n" if framework == "sdk" else "")
        + "def make_tools(db):\n"
        + decorator
        + "    async def upcoming(days: int = 7) -> int:\n"
        + "        return days\n"
        + decorator
        + "    def inbox():\n"
        + "        return 'read'\n"
        + "    return {'calendar': [upcoming], 'email': [inbox]}\n"
    )
    return files


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("selection, expected", [
    ("groups['calendar'] + groups['email']", ["upcoming", "inbox"]),
    ("groups.get('calendar')", ["upcoming"]),
])
def test_closed_over_no_factory_value(tmp_path, framework, selection, expected):
    _write(tmp_path, _grouped(framework, selection))
    observed, warnings = _read(tmp_path, framework)
    assert not warnings
    (only,) = observed
    assert only.tools_complete and only.tool_names == expected
    assert all(any("app.py" in site for site in sites) for sites in only.tool_sites.values())


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("before, after", [
    ("return days", "return db.count(days)"),
    ("return 'read'", "return db.secret"),
    ("return days", "return inbox()"),
    ("return days", "return globals()['my_handler'](days)"),
    ("return days", "return getattr(db, 'count')(days)"),
    ("int = 7", "int = runtime()"),
    ("-> int", "-> dynamic()"),
    ("def make_tools", "async def make_tools"),
    ("def make_tools", "@wrap\ndef make_tools"),
    ("async def upcoming", "@wrap\n    async def upcoming"),
    ("async def upcoming", "@wrap()\n    async def upcoming"),
    ("def inbox", "def upcoming"),
    ("return {'calendar'", "consume(inbox)\n    return {'calendar'"),
    ("return {'calendar'", "upcoming.name = 'new'\n    return {'calendar'"),
    ("return {'calendar'", "upcoming = inbox\n    return {'calendar'"),
    ("'email': [inbox]", "'calendar': [inbox]"),
    ("'email': [inbox]", "runtime(): [inbox]"),
    ("'email': [inbox]", "**extra"),
    ("'email': [inbox]", "'email': [missing]"),
    ("'email': [inbox]", "'email': [make_more()]"),
    ("'email': [inbox]", "'email': [*extra]"),
])
def test_unproven_member_or_factory_remains_an_explicit_limit(tmp_path, framework, before, after):
    files = _grouped(framework, "groups['calendar']")
    assert before in files["factory.py"]
    files["factory.py"] = files["factory.py"].replace(before, after)
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, framework)
    assert observed and warnings and all(not row.tools_complete and not row.tool_names for row in observed)


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("use", [
    "groups['calendar'].clear()",
    "groups['calendar'][0].__name__ = 'changed'",
    "groups['calendar'][0].__code__ = write.__code__",
    "groups['calendar'] = []",
    "groups.update({'calendar': []})",
    "alias = groups['calendar']\nalias.clear()",
    "def patch():\n    groups['calendar'].clear()\npatch()",
    "consume(groups)",
    "consume(groups['email'])",
    "other = make_tools(runtime())\nconsume(other)",
    "make_tools.__code__ = write.__code__",
    "dispatch = make_tools\nconsume(dispatch)",
    "a.tools.clear()",
])
def test_tools_groups_do_not_bypass_mutation_or_escape_limits(tmp_path, framework, use):
    files = _grouped(framework, "groups['calendar']")
    files["app.py"] += use + "\n"
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, framework)
    assert observed and warnings and all(not row.tools_complete and not row.tool_names for row in observed)


@pytest.mark.parametrize("before, after", [
    ("from agents import function_tool", "from other import function_tool"),
    ("from agents import function_tool", ""),
    ("def make_tools", "function_tool = other\ndef make_tools"),
    ("def make_tools", "import agents\nagents.function_tool = other\ndef make_tools"),
    ("def make_tools(db)", "def make_tools(function_tool)"),
    ("@function_tool", "@function_tool()"),
    ("@function_tool", "@function_tool\n    @function_tool"),
    ("@function_tool", ""),
])
def test_sdk_decorator_provenance_is_required(tmp_path, before, after):
    files = _grouped("sdk", "groups['calendar']")
    files["factory.py"] = files["factory.py"].replace(before, after)
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, "sdk")
    assert observed and warnings and all(not row.tools_complete and not row.tool_names for row in observed)


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_nested_groups_preserve_three_sites_and_target_definition(tmp_path, framework):
    from tests.test_imported_tool_bindings import _commit, _compare, _git

    _git(tmp_path, "init", "-q", "-b", "main")
    base = _commit(tmp_path, _grouped(framework, "groups['calendar']"))
    head = _commit(tmp_path, _grouped(framework))
    report = _compare(tmp_path, base, head)
    assert report["comparison_status"] == "compared"
    (row,) = report["rows"]
    assert (row["agent"], row["tool"], row["change"]) == ("Built", "inbox", "added")
    after = row["after"]
    assert sorted(after["construction_sites"]) == ["app.py:5", "app.py:6", "builders.py:3"]
    assert after["definition"]["source"] == "factory.py"
    assert after["definition"]["line"] == (7 if framework == "sdk" else 4)
    assert report == _compare(tmp_path, base, head)


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_captured_value_does_not_produce_a_stated_binding_change(tmp_path, framework):
    from tests.test_imported_tool_bindings import _commit, _compare, _git

    _git(tmp_path, "init", "-q", "-b", "main")
    base = _commit(tmp_path, _grouped(framework, "groups['calendar']"))
    files = _grouped(framework)
    files["factory.py"] = files["factory.py"].replace("return 'read'", "return db.check_emails()")
    head = _commit(tmp_path, files)
    report = _compare(tmp_path, base, head)
    assert report["comparison_status"] == "partial"
    assert report["head"]["limits"]
    assert all(row["change"] not in {"added", "changed", "removed"} for row in report["rows"])


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_each_distinct_caller_keeps_only_its_own_member_site(tmp_path, framework):
    files = _grouped(framework, "groups['calendar']")
    files["app.py"] += "b = build(groups['email'])\n"
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, framework)
    assert observed and warnings and all(not row.tools_complete for row in observed)
    sites = {
        name: {site for row in observed for site in row.tool_sites.get(name, [])}
        for name in ("upcoming", "inbox")
    }
    assert sites["upcoming"] == {"app.py:5", "app.py:6", "builders.py:3"}
    assert sites["inbox"] == {"app.py:5", "app.py:7", "builders.py:3"}


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_caller_condition_survives_the_dictionary_projection(tmp_path, framework):
    files = _grouped(framework, "groups['calendar']")
    files["app.py"] = files["app.py"].replace("a = build(", "if enabled:\n    a = build(")
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, framework)
    assert observed and not warnings
    assert observed[0].tool_conditions["upcoming"] == ["the caller's condition `enabled` holds"]


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_unread_second_builder_call_still_incomplete(tmp_path, framework):
    files = _grouped(framework, "groups['calendar']")
    files["app.py"] += "b = build(runtime())\n"
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, framework)
    assert observed and warnings and all(not row.tools_complete for row in observed)


@pytest.mark.parametrize("framework", ["sdk", "adk"])
def test_dictionary_default_uses_the_callers_own_binding(tmp_path, framework):
    files = _grouped(framework, "groups.get('unknown', [write])")
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, framework)
    assert not warnings
    (row,) = observed
    assert row.tools_complete and row.tool_names == ["write"]


@pytest.mark.parametrize("patch", [
    "import agents\nagents.function_tool = fake",
    "import agents as renamed\nrenamed.function_tool = fake",
    "from agents import function_tool as ft\nft.__code__ = fake.__code__",
    "from factory import make_tools\nmake_tools.__code__ = replacement.__code__",
    "import factory\nfactory.function_tool = replacement",
])
def test_sdk_decorator_patched_in_another_module_is_unproven(tmp_path, patch):
    files = _grouped("sdk", "groups['calendar']")
    files["patches.py"] = patch + "\n"
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, "sdk")
    assert observed and warnings and all(not row.tools_complete and not row.tool_names for row in observed)


@pytest.mark.parametrize("framework", ["sdk", "adk"])
@pytest.mark.parametrize("projection", ["groups['calendar'] + groups['email']", "groups['calendar']"])
@pytest.mark.parametrize("members", ["[upcoming, inbox]", "[inbox, inbox]"])
def test_repeated_member_within_or_across_groups_withholds_all_projections(
    tmp_path, framework, projection, members,
):
    files = _grouped(framework, projection)
    files["factory.py"] = files["factory.py"].replace("'email': [inbox]", "'email': " + members)
    _write(tmp_path, files)
    observed, warnings = _read(tmp_path, framework)
    assert observed and warnings and all(not row.tools_complete and not row.tool_names for row in observed)
