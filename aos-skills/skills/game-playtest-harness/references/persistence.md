# State, persistence and isolation
What this is: where a game keeps local state (prefs, save files, sign-in credentials, database caches), why two Editors or an Editor and a build on one machine share it, and recipes for a clean slate, a veteran player, and a safe hand-off between passes.
When to read it: before the first reset in any pass; before running a second Editor, a second pass, or a desktop build on the same machine; and whenever a "fresh" player turns out not to be fresh.
Evidence quality: Unity locations come from Unity docs seen through search summaries; Firebase storage details come from fetched SDK source files and GitHub issues. Godot and Unreal locations were not researched and are left to the engine docs.

## Why this matters
A pass is only as trustworthy as its starting state. The two failure modes are quiet: a "new player" who silently carries an old account or unlocked content, and two sessions on one machine overwriting each other's state mid-pass. Both produce findings that do not reproduce, which costs the team more than a missed bug.

The root cause in Unity projects: every location below is keyed by Company Name, Product Name or bundle id from Player Settings, not by the project folder. Two clones of the same project, two Editors, or an Editor and a desktop build of the same game all read and write the same PlayerPrefs, the same persistentDataPath folder and the same Firebase credentials [S37][S39][S41].

## Unity PlayerPrefs locations

| Platform | Location |
|---|---|
| Windows Editor (play mode) | `HKCU\Software\Unity\UnityEditor\<Company>\<Product>` [S38] |
| Windows Player | `HKCU\Software\<Company>\<Product>` [S37] |
| macOS | `~/Library/Preferences/<bundle id>.plist` [S37] (whether the Editor uses a different plist name is Unverified) |
| Linux | `~/.config/unity3d/<Company>/<Product>` [S37] |
| Android | `/data/data/<pkg>/shared_prefs/<pkg>.v2.playerprefs.xml` [S37] |
| iOS | `NSUserDefaults` [S37] |
| WebGL | browser IndexedDB, up to 1 MB [S37] |

PlayerPrefs are stored unencrypted [S37]. Edit > Clear All PlayerPrefs clears the Editor's key only; it does not touch persistentDataPath or credentials.

## Unity `Application.persistentDataPath`

| Platform | Location [S39] |
|---|---|
| Windows Editor and Player | `%userprofile%\AppData\LocalLow\<Company>\<Product>` |
| macOS Editor | `~/Library/Application Support/<Company>/<Product>` |
| Linux | `$XDG_CONFIG_HOME/unity3d` or `$HOME/.config/unity3d` |
| Android | `/storage/emulated/<user>/Android/data/<pkg>/files` |
| iOS | `/var/mobile/Containers/Data/Application/<guid>/Documents` |

On Windows the Editor and a standalone Player share this folder, so a desktop build test can change the save files an Editor pass reads.

## Firebase on desktop and in the Editor

- Since Unity SDK 6.1.0, desktop Auth credentials persist between sessions; reading `CurrentUser` right after creating the Auth instance blocks until the saved user loads [S40].
- The credentials live in the OS credential store, not in PlayerPrefs or LocalLow [S41]:
  - Windows Credential Manager, target name `<namespace>.firebase.<domain>/<app name>[<index>]`, for example `com.my_company.my_app.firebase.auth/app_name[0]`.
  - macOS Keychain, service `<service>.<process hash>.firebase.<domain>`, with a marker key in NSUserDefaults.
  - Linux libsecret, with no fallback when no keyring exists: lookups return empty and stores only log a warning. On a headless Linux runner, every launch is therefore a signed-out user.
- Consequence: clearing PlayerPrefs and deleting the LocalLow folder does not sign the player out. For a new player, sign out through the game, or remove the credential-store entry for the bundle id.
- Realtime Database and Firestore disk persistence use a LevelDB folder, on Windows `%LOCALAPPDATA%\<firebase-project-id>.firebaseio.com` [S42], on macOS `~/Library/Application Support/<bundle id>` [S44]. Opening two Editors on the same Firebase project crashes the second one: "Failed to initialize persistence storage engine ... LOCK: file is in use by another process" [S42]. The issue thread offers no official fix; the options are to disable persistence or not run two Editors [S42].
- Pointing Auth at the Auth Emulator on Windows can fail because the persistence name is built from the auth URL and Windows rejects the colon [S43].
- The 9.2.0 release fixed Database disk persistence on Linux when the app data folder did not exist [S40]; note the SDK version in the report header when state bugs appear.

## Other engines
- **Godot:** saves normally live under `user://`; the per-OS location depends on the Godot version and project settings and was not researched here. Take it from the profile or the Godot docs.
- **Unreal:** SaveGame slots and config land under the project's `Saved/` folder when running in the Editor; packaged-build locations vary by platform. Take them from the profile.
- **Web:** state lives per origin (localStorage, IndexedDB, cookies). A new browser context per pass gives a clean slate (general Playwright practice, not sourced here); record whether a pass reused a context.

## Recipes

### Fresh device (first-run player)
1. Confirm no other Editor or build of this game is running on the machine.
2. Sign out through the game if it has accounts, or remove the credential-store entry for the bundle id.
3. Clear PlayerPrefs (Editor menu, or `PlayerPrefs.DeleteAll()` from executed code) and the persistentDataPath folder for this Company/Product, or only the key prefixes and files the profile lists.
4. If Enter Play Mode options skip domain reload, restart the domain so statics reset (engines.md, section 3).
5. Enter play from the entry scene and capture the first screen. That capture is the proof of a clean start; cite it.

### Veteran player
1. Prefer the project's own dev hooks (rigged saves, unlock commands) from the profile.
2. Otherwise set only the keys the profile names, from executed code, and list every key and value you set in the report header, so the state can be rebuilt.
3. Never hand-edit a save format you have not read the loader for; a malformed save produces a finding about your edit, not about the game.

### Between passes and between agents
- One pass at a time per machine. Two sessions sharing PlayerPrefs, credentials and the LevelDB lock will corrupt each other's evidence, and on Firebase projects can crash an Editor [S42].
- If two isolated sessions are truly needed, fork the identity: a temporary Company or Product Name change forks PlayerPrefs and persistentDataPath, but Player Settings live in the project, so it is a project edit. Do it only with the operator's consent, on a throwaway branch, and revert it. It does not fork Firebase project caches, which are keyed by Firebase project id [S42].
- End every pass by writing down the state you left: signed in or out, prefs changed, files created. The next pass starts from that note.

### Accounts and money
- Use only the test environment the profile names (dev project, emulator, test users). Never touch staging or production data, and never delete an account you did not create in this pass.
- Purchases: use the store's test mode. Unity IAP in the Editor is commonly run against its fake store (Unverified in this research; confirm in the profile). On Android, Play Billing testing uses license testers and has manual scenarios such as a slow card that is declined or approved later [S45]; those need a device and the "Needs device check" label. Never complete a real-money purchase.
