# Interface Contract

The executable is `vel`, available at `/app/target/release/vel`. Invoke it as `vel [--config <path>] <command> ...` from the caller's working directory. Repository commands address the Git repository containing that directory, including linked worktrees. `--config <path>` selects a TOML configuration file.

Command text and text files use UTF-8. Captured output records are plain text without ANSI color sequences. `stdout` carries displayed results; `stderr` carries diagnostics, except for the command-specific records and prompts described below. Successful commands exit `0`. A refusal returns a normal nonzero exit status and a nonempty diagnostic on `stderr`.

A conventional summary has this line form, with the bracketed prefix optional:

```text
[BREAKING CHANGE - ]<description> (<reference>) - <elapsed text>
```

`<reference>` is a lowercase hexadecimal Git commit reference, or `not committed` for verification. `<elapsed text>` is a nonempty single-line human-readable age. Summary fields use literal tab indentation and the labels `Type:` and `Scope:`:

```text
	Type: <commit type>
	Scope: <scope or none>
```

`none` is the displayed absence of a scope. A summary carrying author information also has `	Author: <Git author name>` immediately before the type and scope fields.

A rejected-commit record uses this form:

```text
Errored commit: <hexadecimal Git commit reference> <<Git author name>>
	Commit message:<spacing>'<message summary>'
	Error:<spacing><nonempty reason>
```

The indentation is a literal tab. `<spacing>` is zero or more ASCII spaces after `Commit message:` and `Error:`. The reason is explanatory text.

## `vel verify`

### Invocation

`vel verify <message>` or `vel verify --file <path>` accepts message text as one argument or through a UTF-8 file. `--file -` reads the message from `stdin`.

The switches `--ignore-merge-commits` and `--ignore-fixup-commits` select the corresponding verification options.

### Result

An accepted conventional message emits one conventional summary on `stderr`, with `not committed` as its reference and one `Type:` and one `Scope:` field.

## `vel init`

`vel init [<path>]` addresses the selected initialization directory. With the path omitted, the directory is the current working directory. Its artifacts are a Git repository and `vel.toml`; the configuration is UTF-8 TOML. Git exposes the resulting commit, committed tree, and staged configuration through its ordinary repository interfaces.

## `vel install-hook`

`vel install-hook <hook-type>...` selects hook names as positional arguments. `vel install-hook --all` selects the all-hooks option. `--overwrite` supplies replacement authorization.

An interactive replacement prompt is on `stdout`. It is one line beginning with `Git hook `, followed by the destination path in backticks, and ending with `(Overwrite Y/n)`. The response is read from `stdin` as a line containing `y` or `n`.

A missing configured hook selection exits `2` and emits an `error: invalid value` diagnostic on `stderr` identifying the supplied hook and the argument `[HOOK_TYPE]...`.

## `vel commit`

### Invocation

`vel commit <type> <description> [<scope>]` accepts strings in those positional slots.

| Option | Argument |
| --- | --- |
| `--breaking-change` | switch |
| `--add` | switch |
| `--update` | switch |
| `--edit` | switch |
| `--sign` | switch |
| `--skip-ci` | switch |
| `--skip-ci-override` | marker string |

### Result and editor exchange

The created commit is an ordinary Git commit, with its message, parents, tree, author, and signature available through Git. The command prints one conventional summary on `stderr`; its hexadecimal reference identifies the created commit, and its `Type:` and `Scope:` fields identify the supplied conventional meaning.

For `--edit`, the local editor receives a UTF-8 message file path as an argument and writes the completed message back to that file. `EDITOR` and `VISUAL` provide the local editor command. Cancellation may return either success or a normal nonzero status; a nonzero cancellation has a nonempty `stderr` diagnostic.

## `vel get-version`

`vel get-version` accepts these options:

| Option | Argument |
| --- | --- |
| `--include-prereleases` | switch |
| `--tag` | switch |
| `--package` | configured package name |
| `--fallback` | semantic-version string |

The successful result on `stdout` is one logical line containing the semantic version, or the full tag name for `--tag`.

An invalid fallback includes a diagnostic line beginning `Invalid fallback: ` followed by the supplied fallback text. An invalid package selection exits `2` with a nonempty diagnostic on `stderr`.

## `vel check`

`vel check [<range>]` accepts a revision-range string of the form `<lower>..<upper>`, including an omitted endpoint. The switches are `--from-latest-tag`, `--ignore-merge-commits`, and `--ignore-fixup-commits`.

Violations are returned as rejected-commit records on `stderr`, with a nonzero exit status.

## `vel log`

`vel log` accepts repeatable `--type <type>`, `--author <name>`, and `--scope <scope>` options, plus the switches `--breaking-change` and `--no-error`.

The result is on `stdout`: valid entries use the conventional summary followed immediately by tab-indented `Author:`, `Type:`, and `Scope:` lines, in that sequence. Noncompliant entries use rejected-commit records on `stdout`.

## `vel edit`

`vel edit [--from-latest-tag]` selects history correction. `EDITOR` supplies the editor command. Each editor invocation receives a UTF-8 message file path as its last argument, containing the original message on a line. The editor writes its replacement back to that file. Resulting messages, trees, parents, and commit identities are exposed through the Git repository.

## `vel changelog`

### Invocation

`vel changelog [<range>]` accepts a revision-range string `<lower>..<upper>` with optional endpoints.

| Option | Argument |
| --- | --- |
| `--at` | release tag name |
| `--template` | built-in presentation name or template file path |
| `--remote` | remote host string |
| `--owner` | repository owner string |
| `--repository` | repository name string |
| `--unified` | switch |

### Output

Rendered changelog text goes to `stdout`. Multiple rendered release sections are separated by the literal line `- - -`, with a newline on each side (`\n- - -\n`). Rejected entries are identified by rejected-commit records on `stderr`.

## `vel bump`

### Invocation

`vel bump <selection> [options]` takes a selection spelled `--auto`, `--major`, `--minor`, `--patch`, or `--version <semantic-version>`.

| Option | Argument |
| --- | --- |
| `--package` | configured package name |
| `--include-packages` | switch |
| `--pre` | optional prerelease label or sequence-pattern string |
| `--build` | build-metadata string |
| `--dry-run` | switch |
| `--hook-profile` | configured profile name |
| `--annotated` | tag-message string |
| `--skip-ci` | switch |
| `--skip-ci-override` | marker string |
| `--skip-untracked` | switch |
| `--disable-bump-commit` | switch |

In prerelease sequence patterns, the wildcard is the literal `*`.

### Planning output

A dry-run target is its full tag name on `stdout`, one target per logical line. Coordinated planning uses a separate line for each reported package or global target.

The no-release status is carried on `stdout` by one of these fixed prefixes, followed by explanatory text:

- `No conventional commits for your repository`
- `No conventional commits found for <package-name>`
- `No conventional commits found for your packages`

### Release artifacts and diagnostics

Release artifacts are ordinary Git commits and tags plus changelog files. For single-repository, selected-package, and globally tagged coordinated releases, a release commit header has the form `chore(version): <released-tag><CI-marker-suffix>`, with the optional suffix separated from the tag by a space. Tags are addressable as `refs/tags/<tag-name>`. Global tag names have the form `<tag-prefix><semantic-version>`; package tag names have the form `<package-name>-<tag-prefix><semantic-version>`. An annotated tag carries the expanded annotation text as its Git tag-object message.

A version-regression refusal includes the line `Error: SemVer Error:` on `stderr`. Dirty-state reports use the `stderr` labels `Changes to be committed :` and `Untracked files :`. Hook stdout and stderr are carried on the command's respective output channels. Recovery artifacts are ordinary Git stashes, addressable through Git's stash interface.

## `vel.toml`

The repository configuration file is `vel.toml` at the repository root. A selected configuration file uses the same UTF-8 TOML format.

### Top-level settings

| Key | TOML type and meaning |
| --- | --- |
| `scopes` | array of scope strings |
| `ignore_merge_commits` | boolean merge-ignore option |
| `ignore_fixup_commits` | boolean fixup-ignore option |
| `from_latest_tag` | boolean history-boundary option |
| `tag_prefix` | tag prefix string |
| `skip_ci` | CI marker string |
| `pre` | prerelease sequence-pattern string |
| `skip_untracked` | boolean dirty-repository permission |
| `branch_whitelist` | array of branch glob strings |
| `disable_changelog` | boolean changelog-update option |
| `disable_bump_commit` | boolean release-commit option |
| `generate_mono_repository_global_tag` | boolean global-tag option |
| `generate_mono_repository_package_tags` | boolean package-tag option |

### Commit-type definitions

`[commit_types]` maps each type name to a TOML table, including inline-table notation. A definition has these fields:

| Field | Type and meaning |
| --- | --- |
| `changelog_title` | string changelog heading |
| `omit_from_changelog` | boolean omission option |
| `bump_minor` | boolean minor-increment designation |
| `bump_patch` | boolean patch-increment designation |
| `order` | integer type-group ordering value |

### Changelog settings

`[changelog]` contains string fields `template`, `package_template`, `path`, `remote`, `owner`, and `repository`. They name the global presentation, package presentation, global output path, remote host, repository owner, and repository name. Output paths are relative to the repository root unless supplied as absolute paths.

`authors` is an array of mapping tables, each with string fields `signature` (original Git author name) and `username` (remote username).

### Git hook definitions

`[git_hooks.<event>]` contains either `script = <script-text>` or `path = <script-file-path>`. Both values are strings. A relative script path is relative to the repository root.

### Release command lists and profiles

`pre_bump_hooks`, `post_bump_hooks`, `pre_package_bump_hooks`, and `post_package_bump_hooks` are arrays of command strings.

`[bump_profiles.<profile-name>]` contains `pre_bump_hooks` and `post_bump_hooks` arrays of command strings. Package-specific command lists use `pre_bump_hooks` and `post_bump_hooks` in `[monorepo.packages.<package-name>]`; package profiles use `[monorepo.packages.<package-name>.bump_profiles.<profile-name>]` with those same two fields. Commands are local shell command text.

### Packages

`[monorepo]` has a string `resolver` selecting the manifest interface, spelled `Cargo`, `Maven`, or `Npm`.

`[monorepo.packages.<package-name>]` associates the configured name with these fields:

| Field | Type and meaning |
| --- | --- |
| `path` | package directory string, relative to the repository root |
| `include` | array of additional changed-path glob strings |
| `ignore` | array of excluded changed-path glob strings |
| `changelog_path` | changelog destination string, relative to the repository root unless absolute |
| `public_api` | boolean public-package designation |

### Path and branch patterns

Package `include` and `ignore` patterns use `/` as the path separator. Literal text matches itself; `*` matches text within one path component, `?` matches one character, `**/` matches zero or more directory components, `[abc]` selects a listed character, and `{first,second}` selects an alternative.

Branch patterns support literal branch names and a trailing `*` for a name prefix.

## `release expressions`

Release command strings interpolate expressions between `{{` and `}}`. Their output is text within the supplied command. Annotation strings use `{{latest}}` for the previous semantic version and `{{version}}` for the target semantic version.

The names are `latest` (previous stable version), `version` (target version), `latest_tag` (previous full tag), `version_tag` (target full tag), and `package` (package name).

The version-expression syntax is:

```text
{{<name>[|<fallback-version>][+<amount>major|+<amount>minor|+<amount>patch]...[-<prerelease>][+<build>][.major|.minor|.patch]}}
```

Here `<name>` is `latest`, `version`, `latest_tag`, or `version_tag`; `<amount>` is a decimal integer or is omitted. The `|` introduces a fallback semantic-version string, `-` introduces prerelease text, `+` introduces build text after increment operations, and `.major`, `.minor`, or `.patch` selects a component. The package-name form is `{{package}}`. The interpolated version form is a semantic-version string or a full tag string, and a selected component is a decimal integer rendered as text.

## `.git/hooks`

Installed hook files are addressed as `.git/hooks/<event>` in an ordinary repository. Each file contains UTF-8 script text and has executable permission on Linux.

The event names are `applypatch-msg`, `pre-applypatch`, `post-applypatch`, `pre-commit`, `pre-merge-commit`, `commit-msg`, `post-commit`, `pre-rebase`, `post-checkout`, `post-merge`, `pre-push`, `pre-auto-gc`, `post-rewrite`, `sendemail-validate`, `fsmonitor-watchman`, `p4-changelist`, `p4-prepare-changelist`, `p4-postchangelist`, `p4-pre-submit`, and `post-index-change`.

Commit execution addresses `pre-commit`, `prepare-commit-msg`, `commit-msg`, and `post-commit`. The message-checking events receive the message-file path as their first argument. The prepared or checked message is UTF-8 text. Git repository, index, HEAD, and ref state are accessible to the hook through ordinary Git commands. `core.hooksPath` supplies a custom hook directory.

## `.git/config`

Git configuration is read through the usual local and user Git configuration files, including `.gitconfig` under `HOME`. `user.name` and `user.email` supply the author identity.

Signing configuration uses `commit.gpgSign` (also spelled `commit.gpgsign`), `user.signingkey`, `gpg.format`, `gpg.program`, `gpg.ssh.program`, and `gpg.x509.program`. These hold a signing-enable boolean, identity or key path, format name, and signer command strings respectively. Format spellings are `openpgp`, `ssh`, and `x509`. `GNUPGHOME` selects the OpenPGP or X.509 credential directory. Signed commits carry the standard Git `gpgsig` header and signature payload.

## `.tera`

### Template file and presentation names

Custom templates are UTF-8 Tera text files, commonly named with the `.tera` suffix, selected by path. Rendered output is the template's text, including JSON when the template emits JSON. The operators `| json_encode` and `| safe` expose context values as JSON and pass the rendered text through.

Built-in presentation names are `default`, `full_hash`, and `remote`. Their explicit global monorepo names use the `monorepo_` prefix: `monorepo_default`, `monorepo_full_hash`, and `monorepo_remote`. Their explicit package names use `package_`: `package_default`, `package_full_hash`, and `package_remote`.

### Release context

| Name | Value form and meaning |
| --- | --- |
| `version` | Git reference object for the release tip or target |
| `from` | Git reference object for the preceding release boundary |
| `date` | release timestamp as `YYYY-MM-DDTHH:MM:SS` |
| `commits` | array of commit objects |

A Git reference object has a `tag` string when a tag is represented and an `id` string when a commit identity is available. `id` is a full lowercase hexadecimal Git commit identity. Absent information is represented by an omitted key.

### Commit objects

| Field | Value form and meaning |
| --- | --- |
| `id` | full lowercase hexadecimal commit identity |
| `scope` | scope string or JSON null |
| `summary` | description string |
| `signature` | original Git author-name string |
| `author` | remote username string or JSON null |
| `body` | body string or JSON null |
| `breaking_change` | boolean breaking-change designation |
| `date` | commit timestamp as `YYYY-MM-DDTHH:MM:SS` |
| `type` | changelog heading string |
| `type_order` | integer group-order value |
| `footers` | array of footer objects |

A footer object has one of these JSON shapes:

```text
{"github_co_authored_by":{"user":<original name string>,"username":<remote username string or null>}}
{"github_closes":{"gh_reference":<reference string without the hash sign>}}
{"footer":{"token":<token string>,"content":<content string>}}
```

### Additional context

Remote context exposes `platform` as `https://<remote>`, `owner` as the owner string, and `repository_url` as `https://<remote>/<owner>/<repository>`.

Package rendering exposes the string `package_name`. Global monorepo context exposes `packages`, an array of objects with a `package_name` string, a `version` Git reference object, and `from` as a Git reference object or JSON null.

### Filters and macros

`commits | unscoped` returns an array of commit objects. `commits | group_by_type` returns an array of two-element arrays `[<heading string>, <array of commit objects>]`. `upper_first` takes a string and returns a string.

Import the built-in entry macros with `{% import "macros" as macros %}`. The calls `macros::simple(commit=<commit>)`, `macros::fullhash(commit=<commit>)`, and `macros::remote(commit=<commit>)` return rendered Markdown entry text in their respective presentation formats.

## `CHANGELOG.md`

### Destinations and framing

The global release changelog is `CHANGELOG.md` at the repository root, or the configured changelog destination. A package release changelog is `CHANGELOG.md` within its package directory, or that package's configured destination.

A changelog file is UTF-8 text. Its header and release sections are divided by the literal horizontal-rule line `- - -`. Newly rendered release text is between consecutive `\n- - -\n` delimiters. For a custom template, that enclosed text is the template output, including a JSON document when the template renders JSON.

### Markdown presentation

Built-in presentations produce Markdown headings and list entries. A release heading carries its full tag name, optionally followed by ` - <date>`. A type heading carries its changelog title. Scoped default entries carry the scope as emphasized inline text.

The default entry's reference carrier has the form `<summary> - (<hexadecimal Git reference>) - <author>`, within a Markdown list item that can also carry a scope and breaking-change notation. The remote entry's reference carrier has the form `<summary> - ([<hexadecimal Git reference>](<commit-link>)) - <author>`. The full-identifier entry has the form `<full-id> - <summary> - <author>`. In default, full-identifier, and remote entries a present scope precedes the summary as `(<emphasized scope>) `; Markdown emphasis surrounds the scope text. The author field carries the Git author name or mapped username, with optional Markdown emphasis or `@` decoration for a mapped username. Package-update entries carry the package name and version.

Remote presentation links have destinations `https://<remote>/<owner>/<repository>/commit/<full-id>` for commits, `https://<remote>/<owner>/<repository>/compare/<from>..<to>` for comparisons, and `https://<remote>/<username>` for mapped authors. The comparison endpoints are the release's boundary and tip references.

The default changelog heading labels for `feat` and `fix` are `Features` and `Bug Fixes`, respectively.

## `Cargo.toml`

The Cargo manifest interface uses root `Cargo.toml` and member `Cargo.toml` files in UTF-8 TOML. The root `[workspace]` table has `members`, an array of member-directory strings, and `resolver`, a string. Member `[package]` fields are string `name`, `version`, and `edition`. `[dependencies]` maps dependency names to dependency specifications, including inline tables with a string `path`. Member source files use the ordinary Cargo layout, including `src/lib.rs`.

## `Cargo.lock`

The Cargo workspace lockfile is `Cargo.lock` at the workspace root, in UTF-8 TOML. Its root `version` is an integer lock-format version. Each `[[package]]` entry has string `name` and `version` fields and can have a `dependencies` array of dependency-name strings.

## `package.json`

The Npm manifest interface uses root and member `package.json` files in UTF-8 JSON. The root `workspaces` field is an array of member-directory strings. A member `name` is a string. Member `dependencies` and `devDependencies` are objects mapping dependency names to version-specification strings.

## `pom.xml`

The Maven manifest interface uses root and module `pom.xml` files in XML. The `project` element contains `modelVersion`, `groupId`, `artifactId`, `version`, and, for the root, `packaging` and `modules/module`. The module values name directories. Module dependency records are `dependencies/dependency` elements containing `groupId`, `artifactId`, and `version` text elements.
