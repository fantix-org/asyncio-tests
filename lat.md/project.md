# Project

How `asyncio-tests` is packaged, licensed and developed. The choices follow from two facts: the package builds on CPython's own tests, and it only works on interpreters that ship them.

## Distribution

A pure-Python distribution with no runtime dependencies, published as `asyncio-tests` and imported as `asyncio_tests`.

[[pyproject.toml]] builds it with hatchling from a `src/` layout. The layout keeps the working tree off `sys.path`, so the self-tests only pass against an installed copy, which is also how consumers will use the package.

- The sdist lists its contents explicitly. Hatchling reads only the top-level `.gitignore`, so its default selection ships `lat.md/` together with that directory's git-ignored local configuration and search cache.
- `requires-python` is not declared, because the supported Python range is still an [[plan#Open decisions|open decision]]. As a side effect hatchling tags the wheel `py2.py3-none-any`.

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

### Where the test package is available

Not every Python distribution ships the `test` package, and the ones most convenient for development are among those that leave it out.

| Distribution | Ships `test.test_asyncio` | Checked |
|---|---|---|
| Homebrew | yes | 3.11.18, 3.12.16, 3.13.18, 3.14.11, 3.15.3 |
| Source build of CPython | yes | `main` |
| GitHub `actions/setup-python` | yes | 3.9.25, 3.15.3 (package contents) |
| uv-managed | no | 3.10 to 3.12 |
| Python bundled with macOS | no | 3.9.6 |

## Self-tests

The package's own tests use plain `unittest` and live in [[tests]], so they run wherever CPython's suite runs and add no development dependency. What they verify is specified in [[self-tests]].

Run them with `python -m unittest` from the repository root, in an environment where the package is installed. `tests` is a regular package because unittest discovery only descends into directories that are packages, and because the mechanics tests refer to [[tests/synthetic.py]] by its import name.

pytest runs the same suite, but it is not a development dependency and nothing depends on it.

`lat check` only reads files that git tracks. A new test file is invisible to it, and its specifications are reported as lacking a code mention, until the file is added to the index; `git add -N` is enough.

## Continuous integration

[[.github/workflows/ci.yml]] runs the self-tests on GitHub Actions for every push to `main` and every pull request, on Linux, macOS and Windows. The repository is hosted at `github.com/fantix-org/asyncio-tests`.

- Windows is in the matrix because the stock loop there is the proactor loop, while Linux and macOS use the selector loop.
- The interpreters come from `actions/setup-python`, which [[project#Development environment#Where the test package is available|ships the test package]]. The matrix names only Python versions the package has been verified on.
- The package is installed with pip, not in editable mode, and the tests run from the repository root. With the `src/` layout that tests the installed copy.
- The tests run verbosely and each job has a time limit, so that a hanging loop test is cut off and the log names it.
- A newer run for the same ref cancels the older one.
