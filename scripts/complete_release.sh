#!/usr/bin/env bash
# Add to a GitHub release the script that installs it, and how to get it:
#
#   scripts/complete_release.sh 0.3.0
set -euo pipefail
version=$1
repository=https://github.com/queve-ai/queve-nano

grep -q "QUEVE_NANO_VERSION:-$version}" queve-nano  # The script installs its own version.
notes=$(gh release view "v$version" --json body --jq .body)
gh release upload "v$version" queve-nano --clobber
gh release edit "v$version" --notes-file - <<NOTES
**[Documentation of $version]($repository/tree/v$version/docs/product)**

To install this version:

\`\`\`bash
curl -fsSL https://raw.githubusercontent.com/queve-ai/queve-nano/main/install.sh | QUEVE_NANO_VERSION=$version sh
\`\`\`

$notes
NOTES
