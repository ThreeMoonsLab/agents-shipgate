"""Wire versions shared by the lazy CLI entry points and schema publication."""

from typing import Literal

CAPABILITY_DIFF_SCHEMA_VERSION: Literal["0.4"] = "0.4"
CAPABILITY_DIFF_SCHEMA_PATH = f"docs/capability-diff-schema.v{CAPABILITY_DIFF_SCHEMA_VERSION}.json"
APPLICATION_COMPARISON_SCHEMA_VERSION: Literal["0.5"] = "0.5"
APPLICATION_COMPARISON_SCHEMA_PATH = (
    f"docs/application-comparison-schema.v{APPLICATION_COMPARISON_SCHEMA_VERSION}.json"
)
