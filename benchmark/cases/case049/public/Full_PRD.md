# Velmora Full Product Requirements

Velmora is a local Git toolbox for Conventional Commits, semantic releases, changelogs, and independently versioned monorepos.

### FP-01: Repository configuration and commit policy

- Velmora uses repository configuration when present and its defaults when configuration is absent. A caller can select an alternative configuration file. Malformed configuration and unrecognized top-level settings prevent repository history, commit creation, hook installation, version discovery, and release operations from succeeding.

- The default enabled commit types are feat, fix, build, ci, chore, docs, perf, refactor, revert, style, and test. Configuration can add types and override properties of built-in types while retaining their other defaults when the definition supplies a changelog heading, an omission choice, or an increment choice. An empty definition disables a type. Verification and history validation reject types outside the enabled set.

- Without a configured scope restriction, any syntactically valid scope is accepted. A configured list permits only its members; an empty list prohibits scoped commits. Unscoped messages remain permitted.

- For commit creation and release commits, requesting CI skipping appends a CI skip marker to the description. Supplying a marker for that invocation also requests CI skipping and overrides the repository marker; otherwise the repository marker overrides the default marker, which is [skip ci].

### FP-02: Conventional commit message verification

- A caller outside a repository, or inside a repository with a usable local Git author identity, can verify a supplied message, a message read from a file, or a message read from standard input without creating a Git commit. Accepted messages follow the Conventional Commits 1.0.0 message structure, subject to the configured type and scope policy. The result exposes the description, type, optional scope, and whether the message declares a breaking change.

- Comment lines and surrounding blank space in supplied message text are excluded from validation.

- Malformed message structure, disabled commit types, disallowed scopes, and missing or unreadable input files prevent successful verification and produce diagnostics.

- Merge-message ignoring and fixup-message ignoring are disabled by default and can each be enabled through configuration or for an invocation. Merge-message ignoring accepts messages beginning with Merge followed by a space, or with Pull request; fixup-message ignoring accepts messages beginning with fixup!, squash!, or amend! without requiring a conventional message.

### FP-03: Repository initialization

- Initializing a new target directory creates a Git repository, a default Velmora configuration, and an initial conventional chore commit containing the initialized files. Initialization requires a usable local Git author identity.

- Initializing an existing Git repository writes and stages a default Velmora configuration without adding a commit.

- Initialization refuses to replace an existing configuration and preserves its contents. A target that cannot be created or written causes an initialization failure.

### FP-04: Shared Git hook installation

- A repository can define Git hooks as embedded scripts or existing script files and install selected configured hooks or all configured hooks. Supported events are patch-message checking; before and after patch application; before commits and merge commits; commit-message checking; after commits; before rebases; after checkouts and merges; before pushes and automatic garbage collection; after history rewrites; email validation; filesystem monitoring; Perforce changelist, changelist preparation, post-changelist, and pre-submit events; and index changes. Installed hooks retain the supplied script contents and are executable by Git on Linux.

- If a hook already exists, installation asks whether to replace it and preserves it when replacement is declined. Explicit overwrite authorization replaces it without an interactive decision.

- Requesting a hook absent from configuration is refused as an invalid hook selection identifying the requested event. An unreadable script source or an unwritable hook destination causes installation failure.

### FP-05: Conventional commit creation

- Given an enabled type, a description, an optional scope, and staged changes, Velmora creates a Git commit whose message follows Conventional Commits 1.0.0 and whose tree contains the staged changes. A caller can mark the commit as breaking and receives a commit summary identifying its conventional meaning.

- A caller can request staging of all changed and new files, or request staging updates to tracked files while leaving new files untracked. Without a staging request, only already staged changes enter the commit.

- A caller can use a local editor to add a body and footers to the supplied commit description. The resulting message retains the invocation’s type, description, and scope; a breaking marker supplied through either the invocation or the edited message makes the commit breaking. Removing all non-comment content cancels the commit.

- Commit creation requires a Git repository, a usable Git author identity, and staged changes differing from the current commit, or a nonempty staged tree for the first commit. Missing prerequisites, malformed message structure, disabled types, and disallowed scopes prevent successful completion.

- Existing executable Git hooks for checking changes, preparing the message, checking the message, and following a completed commit are invoked for their respective commit events. A failing hook causes the command to report failure. A configured custom Git hook directory is honored.

- When signing is requested explicitly or enabled by Git configuration, the created commit has a verifiable signature from the configured local signing identity when that identity is usable. OpenPGP, SSH, and X.509 signing formats are supported when their local signing tools and credentials are available. The configured local signing program is honored. Absence of usable signing credentials or signing failure prevents successful completion and leaves committed history unchanged.

- Commit creation also works in a Git worktree and records the commit on that worktree’s checked-out branch.

### FP-06: Monorepo change attribution

- A repository can define named packages with repository-relative content directories. A commit belongs to a package when it changes a file inside that package directory or matched by an additional configured inclusion glob, except files matched by a configured exclusion glob. Patterns are relative to the repository root. Exclusion takes precedence over directory membership and additional inclusion.

- Package change attribution includes additions, modifications, and deletions.

- Global monorepo changes comprise the root commit and later commits changing a file outside all configured package directories. Additional package inclusion and exclusion patterns do not change this global classification.

- Path selection supports literal paths, a wildcard for text within one path component, a wildcard for one character, recursive directory wildcards including zero directory components, character classes, and alternatives.

### FP-07: Version discovery

- Version discovery identifies the greatest eligible version among tags reachable from the checked-out history, ordered by Semantic Versioning 2.0.0 using the tags’ version components. Non-version tags are ignored. Stable versions are selected by default; explicitly including prereleases makes them eligible too. Version selection is specified for tags with distinct semantic precedence.

- Discovery supports unprefixed version tags and histories whose version tags consistently use a configured common prefix. The prefix is separate from the semantic version and is included when full tag names are requested. A caller can retrieve either the semantic version alone or the full recognized tag name.

- With configured monorepo packages, global version discovery excludes package versions, and selecting a named package considers only that package’s version tags.

- If no eligible version exists, discovery fails as an unavailable version unless the caller supplies a fallback. The fallback is returned only when no eligible version exists. A fallback that is not valid Semantic Versioning 2.0.0 is refused even when an eligible tag exists; an unknown package is refused as an invalid package selection.

### FP-08: Commit history compliance checking

- Checking repository history validates its commit messages against Conventional Commits 1.0.0 and the configured commit policy. A history with no violations succeeds; otherwise the operation fails and identifies the offending commits, their authors, their message summaries, and the reason each is noncompliant.

- For linear histories with an untagged root commit, checking covers history through the checked-out tip by default. A caller can instead select an explicit revision range or request changes since the latest stable version tag; configuration can also make the latest-tag selection the default. For a range from an earlier non-root commit to a later commit in linear history, the lower boundary is excluded and the upper boundary is included. An omitted lower boundary selects the beginning of history and an omitted upper boundary selects the checked-out tip. An explicit range takes precedence over a latest-tag default from configuration.

- Checking can exclude Git commits with multiple parents and can exclude Git fixup, squash, and amend messages. Each exclusion is disabled by default and can be enabled for the invocation or in configuration.

- Checking refuses unknown revisions, invalid ranges, a request for the latest-tag boundary when no eligible tag exists, and simultaneous explicit-range and latest-tag selection as invalid history selections.

### FP-09: Conventional commit history search

- For histories with an untagged root commit, the conventional log displays repository commits with their identity, author, description, type, optional scope, and breaking-change distinction. Noncompliant entries appear with their validation problem unless the caller requests their omission. Ordinary Git merge-message entries are omitted.

- A caller can restrict valid entries by commit type, author name, scope, and breaking-change status. Multiple selected values within a category are alternatives; restrictions from different categories must all hold. Author selection also restricts noncompliant entries; type, scope, and breaking-change restrictions apply to valid entries.

- Log display does not change repository history. Running it without an accessible Git repository fails as a missing-repository operation.

### FP-10: Correction of noncompliant history

- For linear Git history with a compliant root commit, a caller can edit noncompliant later commit messages using a local editor. Supplying valid single-line replacements rewrites those messages and descendant commit identities while retaining the committed file contents and the messages of compliant commits.

- A caller can restrict corrections to commits since the latest stable version tag, leaving older messages unchanged; configuration can also make this selection the default. When no selected commits need correction, no history rewrite is performed.

- History correction requires a configured local editor and an accessible Git repository. A missing editor, an unavailable latest-tag boundary, or failure to launch the editor prevents successful completion.

### FP-11: Changelog generation and customization

- A caller can generate a changelog from repository history, a revision range, or a selected release tag. For linear histories with an untagged root commit, the default selection covers history through the checked-out tip; version tags divide it into releases, with unreleased changes identified separately and displayed before released sections, which appear from newest to oldest along the history. A selected release tag covers changes after its previous eligible version tag through the selected tag, or from the beginning of history when there is no previous version tag. In that first release, the exposed preceding boundary identifies the root commit.

- For ranges from an earlier non-root commit to a later commit in linear history, changelog selection excludes the lower boundary and includes the upper boundary. For histories with an untagged root commit, omitting the lower boundary includes the beginning of history; omitting the upper boundary uses the checked-out tip. In a linear history, when the upper endpoint precedes the lower, changelog generation fails because the range selects no commits. Unknown revisions, nonexistent release tags, and invalid range selections fail as invalid history selections.

- Changelogs include accepted conventional commits and their descriptions, scopes, authors, and commit references. Malformed or policy-invalid messages are omitted and identified as rejected entries. Changelog dates expose commit timestamps; a release’s date comes from its tip commit.

- Commit types can have customized changelog headings, ordering, and omission. By default every enabled type is included. Default type-group order is feat, fix, perf, revert, docs, test, build, ci, refactor, chore, and style, with ordering values one through eleven respectively. An enabled custom type without a numerical order has order zero. Configured nonnegative numerical ordering replaces the order for the affected enabled types, with lower values first. Breaking-change commits remain included even when their type is configured for omission.

- Three built-in presentations are available for standard, package, global monorepo, and unified changelogs: the default grouped presentation, a complete-commit-identifier presentation, and a remote-linked presentation. The default groups changes by type and scope. The complete-identifier presentation includes complete commit identifiers; its global monorepo and unified display support is limited to package-update contexts in which every included package tip is tagged. With a remote host, repository owner, and repository name supplied, the remote-linked presentation supplies links to commits, release comparisons, and mapped authors.

- Configured author-name mappings replace matching Git author names with remote usernames; unmatched authors retain their Git names. Co-author footers containing a name and optional angle-bracketed email retain the name and apply the same mappings. Issue-closing footers use the verbs close, fix, or resolve in their base, third-person singular, or past-tense forms followed by a hash reference. Custom templates can distinguish those co-authors and closing references from other footers, which retain their token and content.

- A caller can supply a custom changelog template in the Tera 1.20 template language using release versions, boundaries, dates, conventional commit details, authors, bodies, footers, remote context, and package-update context. Templates can group commits by configured changelog heading and type order, select unscoped commits, capitalize the first character of headings, and reuse the built-in entry presentations. Commit type information in templates contains the configured changelog heading; original Git author names and mapped usernames are separately available. A missing, unreadable, malformed, or unrenderable template fails as a template error.

- In a monorepo, the default global changelog lists global changes and package version updates. A unified changelog includes package and global commits together. Package changelogs generated during release contain that package’s attributed changes; package presentation can be configured separately from global presentation.

- Generating a changelog for display does not modify repository files. Disabling changelog updates during releases does not disable generation for display.

- Configuration can select the global changelog destination and a separate destination for each package. An invocation’s presentation choice overrides the configured global presentation; a complete remote context supplied for an invocation overrides the configured remote context.

### FP-12: Release version planning

- A caller can calculate a target version automatically, increment the major, minor, or patch component explicitly, or supply an exact target version. Version values, prerelease labels, and build metadata use Semantic Versioning 2.0.0. An invalid explicit version is refused as an invalid version selection. Requested metadata is validated on version-changing plans and refused when invalid.

- The base version is the greatest eligible stable version for the repository or selected package, or zero for each of the major, minor, and patch components when no stable version exists. Automatic planning considers accepted conventional commits since that version; without a version tag it considers available history. When the checked-out tip is the selected stable tag itself, planning includes that tagged commit. Malformed or policy-invalid messages do not contribute to automatic increments.

- For a base version whose major component is greater than zero, breaking changes require a major increment. Otherwise a commit type configured to trigger a minor increment requires a minor increment, and otherwise a type configured to trigger a patch increment requires a patch increment. The strongest applicable increment wins. By default feat triggers minor and fix triggers patch; other types do not trigger an increment unless configured.

- For a base version whose major component is zero, automatic planning does not promote breaking changes to a major increment. Type-based minor and patch rules still apply.

- A major increment adds one to major and resets minor and patch to zero; a minor increment adds one to minor and resets patch to zero; a patch increment adds one to patch. These increments clear old prerelease and build metadata before applying metadata requested for the new version.

- When accepted conventional commits exist but none requires an increment and no later prerelease raises the target core version, automatic planning reports that no release is needed and performs no release actions or hooks. Automatic single-repository or selected-package planning with no accepted conventional commits fails as an absence of releasable history.

- A caller can attach an exact prerelease label or request a numerical prerelease sequence from a pattern containing exactly one wildcard. Sequencing uses the greatest reachable prerelease above the stable base. For the same target core version, a label matches when its unchanged prefix and suffix match the pattern and the intervening text is a nonnegative decimal integer; that integer increases by one. Numerical continuation is supported for existing integers from 0 through 18446744073709551614 inclusive. An unmatched label, absent prerelease, or higher target core version starts at one. The default sequence uses alpha followed by a numerical identifier, and an invocation’s pattern overrides the configured default. Invalid patterns or invalid resulting labels are refused.

- When the greatest reachable prerelease above the stable base targets a core version above the otherwise calculated target, planning retains that later core version. This rule takes precedence over an otherwise unchanged plan or an explicit lower target. A target without a requested prerelease label finalizes that core version; a requested sequence continues its applicable prerelease numbering. A resulting target below the current stable version is refused as a version regression.

- A dry run reports the planned version or versions without executing hooks, changing files, creating commits, or creating tags. Release safety checks still apply to dry runs.

- In a single-repository or individual-package release, a resulting target equal to the current stable version produces no release actions or hooks.

### FP-13: Release hook workflows and version expressions

- A caller can define ordered local commands to run before and after a release. A selected named release profile replaces the ordinary pre-release and post-release command lists. An unknown selected profile is refused.

- Commands can use the previous stable version, target version, their full tag names, and the current package name for package hooks. A caller can provide a fallback semantic version for an unavailable previous or target version; a fallback does not replace an available version. Package names do not support a fallback. Accessing unavailable version or package information without an applicable fallback prevents successful release. For unavailable global target information when global tagging is disabled, this guarantee applies to post-release commands and to pre-release commands after repository files have changed.

- Version expressions can apply successive major, minor, and patch increments with nonnegative integer amounts, defaulting to one when omitted. Operations apply in the supplied order; a major operation resets minor and patch, and a minor operation resets patch. These expression increments retain existing prerelease and build metadata unless explicitly replaced. Expressions can set prerelease and build metadata and select an individual major, minor, or patch component after the transformations. Full-tag expressions retain package identity and the configured tag prefix; plain-version expressions omit them. Version literals and metadata follow Semantic Versioning 2.0.0; malformed expressions fail as invalid hook expressions.

- Global release commands execute from the repository root when release is invoked there. Package hooks execute in the configured package directory and use that package’s previous and target versions. For coordinated package post-release commands, a previous version whose major, minor, and patch components are all zero is treated as unavailable. Package-specific hook lists override shared package-hook lists, including when an explicit empty list suppresses shared commands. Selecting a profile uses the corresponding package profile for package commands instead of the ordinary package-specific or shared lists.

- Commands in each hook list execute in their declared order. A command failure stops the remaining commands in that list and causes release failure; output and file changes made by executed commands remain observable.

### FP-14: Repository release execution

- For a planned new version in a single-package repository, release execution updates the changelog with the new release while retaining previous entries, runs pre-release commands, creates a conventional version commit containing the changelog and pre-release file changes, tags that commit, and runs post-release commands. Post-release commands observe the created commit and tag.

- Releases require a clean repository by default, including the absence of untracked files. Explicit permission through configuration or an invocation allows existing changes and reports their presence. When an allowed-branch list is nonempty, a named branch must match at least one configured glob pattern or release is refused; an empty list does not restrict named branches. A refusal for repository cleanliness or branch restrictions leaves repository state unchanged.

- Changelog updates can be disabled without disabling release commits and tags. Release commit creation can also be disabled; then the tag points to the current commit and generated file changes remain uncommitted.

- Release tags use the configured prefix and are lightweight by default. A caller can instead create an annotated tag with a message incorporating the previous and target semantic versions. An already existing target tag is not overwritten.

- If a pre-release command fails after changing repository files, release fails, no release tag is created, and the release-related working changes are retained in a recoverable Git stash. A failing post-release command reports failure without promising rollback of the created release.

### FP-15: Coordinated monorepo releases

- Automatic monorepo releases plan each package independently from its attributed conventional changes since its own latest stable release. Packages with no accepted conventional commits or no increase in their major, minor, or patch components are left unreleased. With no packages selected for release, the coordinated operation succeeds without release actions or hooks, even if global changes alone would require an increment. When at least one package requires release and the global plan also requires a new version, the operation creates package changelogs and package tags for the selected versions on a shared version commit, along with a global changelog and global tag by default.

- For an automatic monorepo release with changed public packages, the global increment is the strongest increment contributed by a public package or required by global conventional changes. Packages are public by default; marking a package private excludes its increment from this global calculation.

- A caller can release one configured package independently, updating its changelog and package tag without creating a global release or releasing other packages. Unknown package selections are refused.

- An explicit global major, minor, patch, or exact-version release leaves package versions unchanged by default. Explicitly including packages applies the same version selection to packages with a resulting increase in a major, minor, or patch component. When changelog updates are enabled, an included package with no attributed commits in its selected history prevents successful release. If explicit package inclusion selects no package with an increased major, minor, or patch component, the operation succeeds without release actions or hooks, even when the requested global version would otherwise regress. Including packages with automatic version selection is refused as a conflicting release choice.

- Global and package tag generation can each be disabled for coordinated automatic releases. Disabling global tags leaves package releases available and omits global changelog updates; global release hooks then have no previous or target version context. Disabling package tags suppresses their creation and excludes independently calculated package increments from the global version calculation; the global increment then uses all repository commits since the global stable tag, including commits changing package files. Disabling changelog updates suppresses global and package changelog file updates.

- With a configured Cargo, Maven, or Npm dependency resolver and valid local manifests describing an acyclic workspace, package release commands execute for changed dependencies before changed dependents. Package configuration names match manifest package names. Each workspace uses its ecosystem’s root manifest. Cargo workspaces have an up-to-date dependency lockfile and all required dependencies available locally. Npm workspace discovery supports explicit workspace directories and includes normal and development dependencies between workspace members; Maven dependency ordering covers modules whose directory names match their artifact names. Dependencies outside the workspace do not impose package ordering.

- Coordinated releases run global pre-release commands before package pre-release commands. All selected package and global tags are created before package post-release commands, and global post-release commands follow package post-release commands. Package-specific releases use only the selected package’s hook context.

- Coordinated and individual package releases support dry-run planning, clean-repository checks, branch restrictions, prerelease and build metadata, CI skip markers, and disabling the release commit. A coordinated dry run identifies every planned package version and the planned global version when global tagging is enabled.

