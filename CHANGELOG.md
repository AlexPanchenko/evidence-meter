# Changelog

All notable changes to Evidence Meter are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.2.1] - 2026-12-22

### Fixed

- Importing before the first make migrate now prints one line that names the command to run, instead of a Python traceback, and stores nothing

## [0.2.0] - 2026-12-22

### Added

- `evidence-meter import` stores one team's tracker snapshot for a closed month and prints how many issues and
  transitions it holds
- Importing the same data again is recognised and stores nothing
- A month that is not over yet, or a file that is not a valid snapshot, is refused with a reason and nothing is
  stored
- Names and other person fields in the file are dropped before anything is stored

## [0.1.0] - 2026-12-22

Baseline: the project foundation. The command line only shows help and the version.

[Unreleased]: https://github.com/AlexPanchenko/evidence-meter/compare/v0.2.1...HEAD
[0.2.1]: https://github.com/AlexPanchenko/evidence-meter/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/AlexPanchenko/evidence-meter/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/AlexPanchenko/evidence-meter/releases/tag/v0.1.0
