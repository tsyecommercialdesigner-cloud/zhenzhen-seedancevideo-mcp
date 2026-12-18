# The protected workflow runs this trusted script in the independent source checkout.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_EVENT_NAME -cne 'workflow_dispatch' -or
    $env:GITHUB_REF -cne 'refs/heads/main' -or $env:GITHUB_JOB -cne 'regression' -or
    $env:GITHUB_WORKFLOW_REF -cne "$env:GITHUB_REPOSITORY/.github/workflows/release.yml@refs/heads/main" -or
    !$env:RUNNER_TEMP -or !$env:REGRESSION_JOB -or (git rev-parse HEAD) -cne $env:MAIN_SHA) {
    throw 'Expected qualified release source and regression job'
}
if ((uv --version) -cnotmatch '^uv 0[.]12[.]9( |$)') { throw 'CI requires uv 0.12.9' }
uv sync --locked --managed-python
uv run --frozen python (Join-Path $PSScriptRoot '../ci_release.py')
