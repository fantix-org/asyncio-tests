# Project

How `asyncio-tests` is packaged, licensed and developed. The choices follow from two facts: the package builds on CPython's own tests, and it only works on interpreters that ship them.

## Distribution

A pure-Python distribution with no runtime dependencies, published as `asyncio-tests` and imported as `asyncio_tests`.

[[pyproject.toml]] builds it with hatchling from a `src/` layout. The layout keeps the working tree off `sys.path`, so the self-tests only pass against an installed copy, which is also how consumers will use the package.

- The sdist lists its contents explicitly. Hatchling reads only the top-level `.gitignore`, so its default selection ships `lat.md/` together with that directory's git-ignored local configuration and search cache. The list has [[ruff.toml]], so the [[self-tests#Code quality|code quality tests]] run from an unpacked sdist as they do in the repository.
- `requires-python` is `>=3.11`, the oldest version in the [[project#Continuous integration|CI matrix]]. There is no upper bound. The newest released version that is verified is 3.15, and CI also runs pre-releases of 3.16.

## Licence

The package's own code is Apache-2.0. Tests copied from CPython keep CPython's licence, PSF-2.0, so the distribution carries two licences once it contains such copies.

The PSF licence is not used for the package's own code although CPython's tests are what it builds on. Its text names the PSF as licensor and Python as the software, and the PSF's licence FAQ says it was written only for Python and its standard library.

Code copied from CPython is different: the PSF licence requires that its text and the PSF copyright notice stay with every copy, so such files cannot be relicensed along with the rest.

The copies are the files in [[src/asyncio_tests/_backports]], see [[adapter#Backports]]. [[pyproject.toml]] declares `Apache-2.0 AND PSF-2.0` and lists both licence files, which end up in the wheel and in the sdist.

- [[LICENSE]] is the unmodified Apache-2.0 text.
- [[LICENSE-PSF]] says which files it covers and holds the PSF's copyright notice and the PSF-2.0 text, taken from CPython's `LICENSE`. The older licences in that file belong to SPDX `Python-2.0`, not to `PSF-2.0`, and are left out.
- Each copied file starts with `SPDX-License-Identifier: PSF-2.0`, its source commit, and a summary of every change made to it, which the PSF licence asks of a derivative work.

## Development environment

Development needs an interpreter that ships CPython's `test` package, because every test the package offers comes from `test.test_asyncio`.

uv creates the virtual environment and installs the package into it, always from an interpreter named explicitly. [[pyproject.toml]] sets uv's `python-preference` to `only-system`, so uv refuses to fall back to one of its own interpreters. That setting does not protect against the Python bundled with macOS, which uv treats as a system interpreter. The commands are in [[README.md]].

The only development dependency is Ruff, in the `dev` dependency group of [[pyproject.toml]], which `uv pip install -e . --group dev` installs. [[ruff.toml]] configures it and leaves the CPython copies in [[src/asyncio_tests/_backports]] alone. The group allows only Ruff's current minor release, because Ruff changes its formatting style only in minor releases. [[.git-blame-ignore-revs]] lists the commit that reformatted the code, so that `git blame` skips it once `blame.ignoreRevsFile` points there.

### Where the test package is available

Not every Python distribution ships the `test` package, and the ones most convenient for development are among those that leave it out.

| Distribution | Ships `test.test_asyncio` | Checked |
|---|---|---|
| Homebrew | yes | 3.11.18, 3.12.16, 3.13.18, 3.14.11, 3.15.3 |
| Source build of CPython | yes | `main` |
| GitHub `actions/setup-python` | yes | 3.9.25, 3.15.3 (package contents) |
| `fantix/setup-python-main` | yes | `main` at `b3fb635` on Linux, macOS and Windows |
| deadsnakes archive for Ubuntu | yes, in the package `libpython3.16-testsuite` | nightly build of 3.16 |
| uv-managed | no | 3.10 to 3.12 |
| Python bundled with macOS | no | 3.9.6 |

## Self-tests

The package's own tests use plain `unittest` and live in [[tests]], so they run wherever CPython's suite runs and add no development dependency. What they verify is specified in [[self-tests]].

Run them with `python -m unittest` from the repository root, in an environment where the package is installed. `tests` is a regular package because unittest discovery only descends into directories that are packages, and because the mechanics tests refer to [[tests/synthetic.py]] by its import name.

pytest runs the same suite, but it is not a development dependency and nothing depends on it.

The [[self-tests#Code quality|code quality tests]] need Ruff and are skipped without it, so the suite still runs with nothing but the package installed.

`lat check` only reads files that git tracks. A new test file is invisible to it, and its specifications are reported as lacking a code mention, until the file is added to the index; `git add -N` is enough.

## Continuous integration

[[.github/workflows/ci.yml]] runs the self-tests on GitHub Actions for every push to `main` and every pull request, on Linux, macOS and Windows. It can also be started by hand. The repository is hosted at `github.com/fantix-org/asyncio-tests`.

- Windows is in the matrix because the stock loop there is the proactor loop, while Linux and macOS use the selector loop.
- The interpreters come from `actions/setup-python`, which [[project#Development environment#Where the test package is available|ships the test package]]. The matrix names the released Python versions the package has been verified on, `3.16-dev`, and [[project#Continuous integration#CPython main|CPython `main`]].
- `3.16-dev` is the latest pre-release of Python 3.16 that `actions/setup-python` offers, on all three platforms. A new alpha takes its place without a change to the workflow. It is there for Windows: the proactor loop gets `add_reader()` in 3.16, and the `main` entry runs on Linux only.
- The package is installed with pip, not in editable mode, and the tests run from the repository root. With the `src/` layout that tests the installed copy.
- The `dev` dependency group is installed with the package, so every job runs the [[self-tests#Code quality|code quality tests]]. pip reads dependency groups from version 25.1 on, and the pip bundled with the older Python versions is older. The workflow sets one pip version, which both setup actions install through their `pip-version` input.
- Both setup actions cache pip's downloads with `cache: pip`, keyed on the hash of [[pyproject.toml]], the platform and the Python version.
- The tests run verbosely and each job has a time limit, so that a hanging loop test is cut off and the log names it.
- A newer run for the same ref cancels the older one.

### CPython main

One more entry in the matrix of [[.github/workflows/ci.yml]], `main`, runs the self-tests on CPython `main` built from source, on Linux only. It shows a change in CPython's tests before any release contains it.

- The workflow also runs once a day, because CPython's tests change without any push to this repository. The daily run covers the whole matrix, so it also shows a new patch release of a released version.
- The interpreter comes from the action `fantix/setup-python-main`, which builds the latest commit of `main` in the job and installs it with the `test` package and pip, the way `actions/setup-python` installs a released version. The steps that install the package and run the tests are the same for every entry.
- CPython is built because nothing published follows `main` under a name that stays the same. `actions/setup-python` offers the last alpha, and the nightly archive of deadsnakes names its packages by version, so its package for `main` changes with every new version.
- The action keeps a build in the Actions cache under the commit it was built from. `main` gets many commits a day, so most runs build CPython. On 2026-12-30 the action's step took about 4 minutes on Linux.
- The interpreter and its tests come from the same commit. The tests of `main` cover fixes that only the asyncio of `main` has.
- When `main` does not build, the entry fails, in a pull request as well.
- `main` is not tested on Windows or macOS. One trial run had it on all three platforms and passed; the action's step took about 5.5 minutes on Windows and 1 minute on macOS. What changes in CPython's shared test classes shows on any platform. A change that only affects Windows shows when an alpha with it runs there.
