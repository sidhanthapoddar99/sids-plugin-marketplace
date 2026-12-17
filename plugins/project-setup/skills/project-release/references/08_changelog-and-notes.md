# Changelog, release notes and the release pull request

This page owns what a release tells people: the `CHANGELOG.md` entry, the text of the GitHub Release, the tag name people see, and the pull request each release lands through. How a version moves is `project-setup/references/15_releases.md`; how CI publishes it is `01_releases.md`. The shape follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), as herdr's releases do (https://github.com/herdrdev/herdr/releases).

## The flow

1. **On the branch**, write each change as a bullet under `## [Unreleased]` in `CHANGELOG.md`, in the commit that makes the change, because the author knows best what it changes for people.
2. **`ctl merge <branch>`** sets the version, gates the merged tree and fast-forwards the local default branch. In a repo with release workflows it then prints the three steps below with the version filled in.
3. **Rename `## [Unreleased]`** to `## [<version>] - <YYYY-MM-DD>`, add its compare link at the bottom and point the `[Unreleased]` link at the new tag (§ The changelog), put a new empty `## [Unreleased]` above it, and commit that on the branch.
4. **Open the release pull request.** `git push --follow-tags origin <branch>`, then `gh pr create --base <default> --head <branch> --title 'Release <version>'`. The body is § The pull request. Then add the link it prints under the version's last section (§ Writing each bullet), commit, and push the branch again.
5. **Merge it with a merge commit**, after its CI gate passes. The push of the default branch starts the release workflows. Each one publishes, then tags the merge commit and writes the GitHub Release from the changelog section (§ The GitHub Release). Then `git pull --ff-only` in the main checkout, because the merge commit is on GitHub only.

## Why every release goes through a pull request

- The pull request is the public record. People who follow a project read its pull requests and its releases, and GitHub's "What's Changed" list in each release is built from the pull requests merged since the last one. A push straight to the default branch leaves no entry in either.
- It carries the CI result next to the change, and it closes the issues it fixes with `Closes #N`.
- It holds even with one maintainer, because the readers are the people who use the project, not its reviewers.
- Use a merge commit, not squash or rebase, because both rewrite the branch's commits: the `Release:` commit that `ctl merge` made would leave the history, and the local default branch would no longer be an ancestor of GitHub's, so `git pull --ff-only` would fail.
- One release pull request lands one version. Two versions pushed at once release only the newer one (`01_releases.md` § Versions, tags and releases), so the older one's changelog section would reach no GitHub Release.
- A repo with no release workflow may still push its default branch, as `ctl merge` says there, because nothing it lands reaches people as a release.

To make GitHub enforce it, protect the default branch: require a pull request, require the `gate` check, and allow merge commits. Change those settings only on the user's word (`SKILL.md` § When you run this skill).

## The tag

- The tag of the part that `PRODUCT_PART` names in `scripts/release/versions.sh` is `v<x.y.z>`, such as `v1.4.0`: the product people know the repo by. Set `PRODUCT_PART` before that part's first release. `versions.sh` refuses a part that already has `<part>/v` tags, because the next push would release its version a second time under the new name.
- Every other part's tag is `<part>/v<x.y.z>`, such as `ui/v0.3.0`, so two parts never take the same tag. A `tag:` part, such as a Go module, uses its own prefix (`01_releases.md`).
- The release workflow makes the tag, on the merge commit of the release pull request, after it publishes. Never create that tag by hand, because a tag must name something people can get. Only a `tag:` part's tag comes from `ctl merge`, because its version is the tag.

## The changelog

A product keeps `CHANGELOG.md` at the repo root. A part that is released on its own, beside the product, keeps its own `CHANGELOG.md` in its folder, because one file cannot tell the parts' sections apart. In a repo with several parts, each release workflow names its file with `--changelog <file>`, the product's root file included, because `github-release.sh` reads no changelog there unless one is named.

```markdown
# Changelog

## [Unreleased]

## [1.4.0] - 2026-12-18

### Added
- `tool sync --watch` keeps the mirror up to date as files change, until you press `Ctrl+C`.

### Changed
- `tool sync` skips files larger than 2 GB and lists them at the end. Set `max_size` in `tool.toml` to change the limit.

### Removed
- `tool mirror` is gone. Use `tool sync`, which takes the same flags.

### Fixed
- A sync that is interrupted now resumes where it stopped, and no longer copies every file again. ([#41](https://github.com/acme/tool/issues/41))

Pull request: [#43](https://github.com/acme/tool/pull/43)

## [1.3.2] - 2026-12-02

This is a hotfix for 1.3.1.

### Fixed
- `tool login` works again with a token that holds a `+`. ([#39](https://github.com/acme/tool/issues/39))

Pull request: [#40](https://github.com/acme/tool/pull/40)

[Unreleased]: https://github.com/acme/tool/compare/v1.4.0...HEAD
[1.4.0]: https://github.com/acme/tool/compare/v1.3.2...v1.4.0
[1.3.2]: https://github.com/acme/tool/compare/v1.3.1...v1.3.2
```

- Use only the sections a version has, in this order: Added, Changed, Deprecated, Removed, Fixed, Security. Keep a Changelog sets this order, so a reader finds each section where they expect it.
- Write the heading as `## [<version>] - <YYYY-MM-DD>`, the version bare, because `notes.sh` finds the section by that heading. Link it at the bottom of the file: the compare link from the previous tag to this one, or `https://github.com/<owner>/<repo>/releases/tag/<tag>` for the first release. A compare link between two part tags, such as `compare/ui/v0.2.0...ui/v0.3.0`, works the same way.
- A hotfix may open with one sentence before its sections, such as "This is a hotfix for 1.3.1."

## Writing each bullet

- Write each bullet on one line, however long. Never wrap it, because a GitHub Release turns every newline into a visible line break, and the release text is copied from this file. Let the reader's screen wrap it.
- Lead with the outcome for the person who uses the project: what they can now do, what works differently, what was broken and now works, or what is gone and what to use instead. Use one to three short sentences.
- Leave out function names, file paths and test names, unless the user types them. Put what they do type in backticks: commands, flags, keys, settings and file names, such as `tool sync --watch`, `Ctrl+C` and `max_size`.
- End a bullet with the issues it fixes in brackets, as Markdown links, because a file on GitHub does not link a bare `#41`. Add `thanks @<login>` for an outside contributor who reported or fixed it.
- Link the version's release pull request once, on a line `Pull request: [#<n>](<link>)` after the last section, not on each bullet, because every bullet of a version lands through that one pull request.
- Write no bold run-in titles, no nested bullets and no sub-headings inside a section. Split a big change into several bullets in the right sections.
- Leave out refactors, test changes and CI changes, unless they change what a user sees.

## The GitHub Release

`scripts/release/github-release.sh` writes it, so a person never edits it by hand except to mark a bad release (`01_releases.md` § When a release is bad):

- The title is `<part> <version>`.
- The text is the version's changelog section without its heading, a `---` line, and GitHub's generated notes: the "What's Changed" list of merged pull requests and the "Full Changelog" compare link. Both start at the part's previous tag, so they never cover another part's releases.
- A version with no section gets GitHub's generated notes alone. So does a part in a repo with several parts whose workflow passes no `--changelog`, because a root section headed `1.4.0` may be another part's.

## The pull request

- The title is `Release <version>`, or `Release web 1.4.0, api 0.2.0` when several parts move. `ctl merge` prints it. Any other pull request describes its change in plain words.
- The body is the version's changelog section, the same Added, Changed, Deprecated, Removed, Fixed and Security bullets, one line each, then one `Closes #<n>` line for each issue it fixes, so GitHub closes them when it merges.

```markdown
### Added
- `tool sync --watch` keeps the mirror up to date as files change, until you press `Ctrl+C`.

### Fixed
- A sync that is interrupted now resumes where it stopped, and no longer copies every file again.

Closes #41
```
