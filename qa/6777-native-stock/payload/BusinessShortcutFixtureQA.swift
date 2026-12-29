// V3 private test-only overlay. V2 and its historical validation are retained separately.
// V2 private QA draft (separate from V1); no UI, runtime or network evidence by itself.
// Public engine schema: TelegramMessenger/Telegram-iOS 2efda7549bf859b3dbb66d81012616d4b70ec80d.
// QA-only draft. Never include in product PR. Compile against authorized exact dependency,
// or disclosed pinned public substitute, in an isolated scratch checkout only.
#if os(Linux)
import ApiCredentials
import Foundation
import Glibc
import InputDataUI
import LinuxPortal
import LinuxServices
import LoomCore
import LoomDesktop
@_spi(LoomTools) import LoomUI
import PlatformServices
import Postbox
import SwiftSignalKit
import TelegramCore
import TelegramHelpers
@testable import TelegramStart
import XCTest

final class BusinessShortcutFixtureQA: XCTestCase {
    enum Mode: String {
        case empty, saved, fallback, reversed, unset, localOnly, longList // v1: unchanged
        case hoursAbsent, hoursPresent, savedOutsideNoHours, savedOutsideWithHours, longSelected
        var specifiesHours: Bool {
            switch self {
            case .hoursAbsent, .hoursPresent, .savedOutsideNoHours, .savedOutsideWithHours: return true
            default: return false
            }
        }
        var hasSeededHours: Bool { self == .hoursPresent || self == .savedOutsideWithHours }
        var savedOutside: Bool { self == .savedOutsideNoHours || self == .savedOutsideWithHours }
        var selectsSavedIDs: Bool { self == .saved || self == .longList || self == .longSelected || specifiesHours }
    }
    private func sampleHours() -> TelegramBusinessHours {
        // Monday 09:00–17:00 UTC. Fixed, internal test data, not a local clock or a server result.
        TelegramBusinessHours(timezoneId: "UTC", weeklyTimeIntervals: [.init(startMinute: 540, endMinute: 1020)])
    }
    private func selectedText(_ kind: String) -> String {
        let clause = kind == "AWAY" ? "The studio is closed; leave a note for the next working day. " :
            "Welcome to the studio; tell us about the project you have in mind. "
        return "QA \(kind) FIRST | " + String(repeating: clause, count: 15) + "| QA \(kind) LAST"
    }
    private func refuse(_ reason: String) -> NSError { NSError(domain: "BizShortcutQA." + reason, code: 1) }
    private func requireIsolatedNetwork() throws {
        // Linux guard in addition to the launcher's fresh private HOME/XDG/keyring, OS net
        // namespace without an uplink and closed refusal proxy. A proxy alone is NOT isolation.
        let names = try FileManager.default.contentsOfDirectory(atPath: "/sys/class/net")
        guard Set(names) == Set(["lo"]) else { throw refuse("refusingNonIsolatedNetwork") }
    }
    let selfId = PeerId(namespace: Namespaces.Peer.CloudUser, id: ._internalFromInt64Value(7_770_001))
    // Internal engine schema is documented by the public substitute only. Exact engine readback is mandatory.
    private struct ShortcutCacheFixture: Codable { let shortcuts: [QuickReplyMessageShortcut] }
    private struct Cloud { let id: Int32; let name: String; let count: Int; let text: String }
    private struct Local { let id: Int32; let name: String; let text: String }
    private struct Row: Codable, Equatable { let id: Int32?; let name: String; let count: Int; let messageId: Int32; let text: String }
    private struct Truth: Codable {
        let mode: String; let root: String; let account: String; let rows: [Row]; let savedAway: Int32?; let savedGreeting: Int32?
        let expectedAwayName: String?; let expectedGreetingName: String?; let expectedAwayId: Int32?; let expectedGreetingId: Int32?
        let persistedCloudMessages: Int; let persistedLocalMessages: Int; let remoteRows: [Row]
        let hours: HoursTruth; let schedule: String?; let expectedOutsideRowAtOpen: Bool?
        let selectedAwayPreviewCharacters: Int?; let selectedGreetingPreviewCharacters: Int?
    }
    private struct HoursTruth: Codable {
        let hasHours: Bool; let timezone: String?; let intervals: [[Int]]
        init(_ value: TelegramBusinessHours?) {
            hasHours = value != nil; timezone = value?.timezoneId
            intervals = value?.weeklyTimeIntervals.map { [$0.startMinute, $0.endMinute] } ?? []
        }
    }
    private func first<T>(_ signal: Signal<T, NoError>) throws -> T {
        let arrived = expectation(description: "a Postbox/engine value")
        var result: T?
        let work = (signal |> take(1) |> deliverOnMainQueue).start(next: { value in result = .some(value); arrived.fulfill() })
        defer { work.dispose() }
        wait(for: [arrived], timeout: 90)
        return try XCTUnwrap(result)
    }
    private func completed<T>(_ signal: Signal<T, NoError>) {
        let done = expectation(description: "signal completed")
        let work = (signal |> deliverOnMainQueue).start(completed: { done.fulfill() })
        defer { work.dispose() }
        wait(for: [done], timeout: 90)
    }
    private func cloudRows(_ mode: Mode) -> [Cloud] {
        if mode == .empty || mode == .localOnly { return [] }
        let rows = [Cloud(id: 11, name: "_away", count: 1, text: "QA FALLBACK AWAY UNDERSCORE"),
            Cloud(id: 12, name: "away", count: 2, text: "QA FALLBACK AWAY PLAIN"),
            Cloud(id: 21, name: "hello", count: 1, text: "QA FALLBACK HELLO PLAIN"),
            Cloud(id: 22, name: "_hello", count: 2, text: "QA FALLBACK HELLO UNDERSCORE"),
            Cloud(id: 101, name: "qa_saved_away", count: 3, text: "QA SAVED AWAY — exact ID wins despite earlier aliases"),
            Cloud(id: 201, name: "qa_saved_greeting", count: 2, text: "QA SAVED GREETING — exact ID wins despite earlier aliases")]
        if mode == .longSelected {
            return rows.map { row in
                switch row.id {
                case 101: return Cloud(id: row.id, name: row.name, count: row.count, text: selectedText("AWAY"))
                case 201: return Cloud(id: row.id, name: row.name, count: row.count, text: selectedText("GREETING"))
                default: return row
                }
            }
        }
        if mode == .reversed { return Array(rows.reversed()) }
        if mode == .longList { return rows + (1...24).map { Cloud(id: Int32(300 + $0), name: "qa_extra_\($0)", count: 1, text: "QA EXTRA \($0) — " + String(repeating: "long text ", count: 10)) } }
        return rows
    }
    private func localRows(_ mode: Mode) -> [Local] {
        if mode == .localOnly { return [Local(id: 901, name: "away", text: "QA LOCAL AWAY PLAIN"), Local(id: 902, name: "_away", text: "QA LOCAL AWAY FIRST"), Local(id: 903, name: "hello", text: "QA LOCAL HELLO PLAIN"), Local(id: 904, name: "_hello", text: "QA LOCAL HELLO FIRST")] }
        if mode == .saved { return [Local(id: 905, name: "away", text: "QA LOCAL DUPLICATE — must not replace cloud away")] }
        return []
    }
    private func contact(_ i: Int) -> TelegramUser {
        let id = PeerId(namespace: Namespaces.Peer.CloudUser, id: ._internalFromInt64Value(Int64(7_779_000 + i)))
        return TelegramUser(id: id, accessHash: .personal(id.toInt64()), firstName: "QA Recipient \(i)", lastName: String(repeating: "VeryLongName ", count: 4), username: nil,
            phone: nil, photo: [], botInfo: nil, restrictionInfo: nil, flags: [], emojiStatus: nil, usernames: [], storiesHidden: nil, nameColor: nil,
            backgroundEmojiId: nil, profileColor: nil, profileBackgroundEmojiId: nil, subscriberCount: nil, verificationIconFileId: nil)
    }
    private func cachedSettings(_ mode: Mode, peers: Set<PeerId>) -> (TelegramBusinessAwayMessage?, TelegramBusinessGreetingMessage?) {
        if mode == .empty || mode == .unset { return (nil, nil) }
        let matches = mode.selectsSavedIDs
        let away = TelegramBusinessRecipients(categories: [.existingChats, .contacts], additionalPeers: peers, excludePeers: [], exclude: true)
        let greeting = TelegramBusinessRecipients(categories: [.newChats], additionalPeers: peers, excludePeers: [], exclude: false)
        return (.init(shortcutId: matches ? 101 : 999, recipients: away, schedule: mode.savedOutside ? .outsideWorkingHours : .custom(beginTimestamp: 1_798_000_000, endTimestamp: 1_798_086_400), sendWhenOffline: true),
            .init(shortcutId: matches ? 201 : 998, recipients: greeting, inactivityDays: 14))
    }
    private func message(_ namespace: Int32, _ id: Int32, _ thread: Int64?, _ text: String, _ attributes: [MessageAttribute] = []) -> StoreMessage {
        StoreMessage(id: MessageId(peerId: selfId, namespace: namespace, id: id), customStableId: nil, globallyUniqueId: nil, groupingKey: nil, threadId: thread,
            timestamp: 1_700_000_000 + id, flags: [], tags: [], globalTags: [], localTags: [], forwardInfo: nil, authorId: selfId, text: text, attributes: attributes, media: [])
    }
    private func expectedRows(_ cloud: [Cloud], _ locals: [Local]) -> [Row] {
        cloud.map { Row(id: $0.id, name: $0.name, count: $0.count, messageId: $0.id * 100 + 1, text: $0.text + " #1") } +
            locals.filter { local in !cloud.contains { $0.name == local.name } }.sorted { $0.name < $1.name }.map { Row(id: nil, name: $0.name, count: 1, messageId: $0.id, text: $0.text) }
    }
    private func seedAndVerify(account: Account, mode: Mode, run: URL, root: URL) throws {
        guard account.testingEnvironment, account.peerId == selfId else { throw NSError(domain: "BizShortcutQA.wrongAccount", code: 1) }
        let cloud = cloudRows(mode), locals = localRows(mode)
        let users = mode == .longList ? (1...24).map(contact) : []
        let friends: Set<PeerId> = users.isEmpty ? [PeerId(namespace: Namespaces.Peer.CloudUser, id: ._internalFromInt64Value(7_770_002))] : Set(users.map(\.id))
        let (away, greeting) = cachedSettings(mode, peers: friends)
        let hours = mode.hasSeededHours ? sampleHours() : nil
        let expected = expectedRows(cloud, locals)
        let cache = ShortcutCacheFixture(shortcuts: cloud.map { QuickReplyMessageShortcut(id: $0.id, shortcut: $0.name) })
        var config = AppConfiguration.defaultValue
        config.data = .dictionary(["business_promo_order": .array([.string("quick_replies"), .string("greeting_message"), .string("away_message")])]); config.hash = 0
        let wrote = try first(account.postbox.transaction { transaction -> Bool in
            guard let state = transaction.getState() as? AuthorizedAccountState, state.peerId == self.selfId, state.isTestingEnvironment,
                let me = transaction.getPeer(account.peerId) as? TelegramUser, let preference = PreferencesEntry(cache) else { return false }
            var flags = me.flags; flags.insert(.isPremium)
            transaction.updatePeersInternal([me.withUpdatedFlags(flags)], update: { _, new in new })
            if !users.isEmpty {
                transaction.updatePeersInternal(users, update: { _, new in new })
                transaction.replaceContactPeerIds(friends)
            }
            transaction.updatePeerCachedData(peerIds: [account.peerId]) { _, existing in
                let data = (existing as? CachedUserData ?? CachedUserData()).withUpdatedAwayMessage(away).withUpdatedGreetingMessage(greeting)
                return mode.specifiesHours ? data.withUpdatedBusinessHours(hours) : data // do not touch legacy hours
            }
            transaction.setPreferencesEntry(key: PreferencesKeys.shortcutMessages(), value: preference)
            transaction.setPreferencesEntry(key: PreferencesKeys.appConfiguration, value: PreferencesEntry(config))
            var messages: [StoreMessage] = []
            for row in cloud { for i in 1...row.count { messages.append(self.message(Namespaces.Message.QuickReplyCloud, row.id * 100 + Int32(i), Int64(row.id), row.text + " #\(i)")) } }
            for row in locals { messages.append(self.message(Namespaces.Message.QuickReplyLocal, row.id, nil, row.text, [OutgoingQuickReplyMessageAttribute(shortcut: row.name)])) }
            _ = transaction.addMessages(messages, location: .Random)
            for row in cloud {
                transaction.replaceMessageTagSummary(peerId: self.selfId, threadId: Int64(row.id), tagMask: [], namespace: Namespaces.Message.QuickReplyCloud,
                    customTag: nil, count: Int32(row.count), maxId: row.id * 100 + Int32(row.count))
                transaction.closeHistoryRange(peerId: self.selfId, threadId: Int64(row.id), namespace: Namespaces.Message.QuickReplyCloud, space: .everywhere, range: 1 ... Int32.max)
            }
            return true
        })
        guard wrote else { throw NSError(domain: "BizShortcutQA.seedRefused", code: 1) }
        // Independently validate every inserted message in a new transaction. The manually seeded
        // tag summary and displayed top message alone do not prove that the remaining rows exist.
        let persisted = try first(account.postbox.transaction { transaction -> Bool in
            for row in cloud { for i in 1...row.count {
                let id = MessageId(peerId: self.selfId, namespace: Namespaces.Message.QuickReplyCloud, id: row.id * 100 + Int32(i))
                guard let message = transaction.getMessage(id), message.id == id,
                      message.threadId == Int64(row.id), message.text == row.text + " #\(i)" else { return false }
            } }
            for row in locals {
                let id = MessageId(peerId: self.selfId, namespace: Namespaces.Message.QuickReplyLocal, id: row.id)
                guard let message = transaction.getMessage(id), message.id == id, message.threadId == nil,
                      message.text == row.text,
                      message.attributes.compactMap({ ($0 as? OutgoingQuickReplyMessageAttribute)?.shortcut }) == [row.name] else { return false }
            }
            return true
        })
        guard persisted else { throw NSError(domain: "BizShortcutQA.rawMessageReadbackMismatch", code: 1) }
        let engine = TelegramEngine(account: account)
        let remoteList = try first(engine.accountData.shortcutMessageList(onlyRemote: true) |> filter { !$0.isLoading })
        let remoteRows = remoteList.items.map { Row(id: $0.id, name: $0.shortcut, count: $0.totalCount, messageId: $0.topMessage.id.id, text: $0.topMessage._asMessage().text) }
        guard remoteRows == expectedRows(cloud, []) else { throw NSError(domain: "BizShortcutQA.remoteReadbackMismatch", code: 1) }
        let list = try first(engine.accountData.shortcutMessageList(onlyRemote: false) |> filter { !$0.isLoading })
        let read = list.items.map { Row(id: $0.id, name: $0.shortcut, count: $0.totalCount, messageId: $0.topMessage.id.id, text: $0.topMessage._asMessage().text) }
        XCTAssertEqual(read, expected)
        let actualAway = try first(engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessAwayMessage(id: account.peerId)))
        let actualGreeting = try first(engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessGreetingMessage(id: account.peerId)))
        // Use a fresh transaction, then EngineData; do not infer hasHours from the seed or schedule.
        // A missing CachedUserData object must not be mistaken for a present object's nil hours.
        let rawSettings = try XCTUnwrap(try first(account.postbox.transaction { t in
            t.getPeerCachedData(peerId: account.peerId) as? CachedUserData
        }))
        let actualHours = try first(engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessHours(id: account.peerId)))
        guard rawSettings.businessHours == actualHours, !mode.specifiesHours || actualHours == hours,
              rawSettings.awayMessage == away, rawSettings.greetingMessage == greeting,
              rawSettings.awayMessage == actualAway, rawSettings.greetingMessage == actualGreeting else {
            throw refuse("rawOrEngineSettingsMismatch")
        }
        let actualConfig = try first(engine.data.get(TelegramEngine.EngineData.Item.Configuration.App()))
        XCTAssertEqual(actualAway, away); XCTAssertEqual(actualGreeting, greeting); XCTAssertEqual(actualConfig, config)
        guard read == expected, actualAway == away, actualGreeting == greeting, actualConfig == config else { throw NSError(domain: "BizShortcutQA.engineReadbackMismatch", code: 1) }
        let selection: (String?, String?, Int32?, Int32?)
        switch mode {
        case .saved, .longList, .longSelected, .hoursAbsent, .hoursPresent, .savedOutsideNoHours, .savedOutsideWithHours: selection = ("qa_saved_away", "qa_saved_greeting", 101, 201)
        case .fallback, .unset: selection = ("_away", "hello", 11, 21)
        case .reversed: selection = ("away", "_hello", 12, 22)
        case .localOnly: selection = ("_away", "_hello", nil, nil)
        case .empty: selection = (nil, nil, nil, nil)
        }
        let selectedAway = selection.2.flatMap { id in read.first { $0.id == id } }
        let selectedGreeting = selection.3.flatMap { id in read.first { $0.id == id } }
        if mode == .longSelected {
            guard actualAway?.shortcutId == 101, actualGreeting?.shortcutId == 201,
                  selectedAway?.text == selectedText("AWAY") + " #1", selectedGreeting?.text == selectedText("GREETING") + " #1",
                  (selectedAway?.text.count ?? 0) > 800, (selectedGreeting?.text.count ?? 0) > 800 else { throw refuse("selectedPreviewTooShortOrWrong") }
        }
        let schedule: String?
        switch actualAway?.schedule {
        case .some(.always): schedule = "always"
        case .some(.outsideWorkingHours): schedule = "outside"
        case .some(.custom): schedule = "custom"
        case .none: schedule = nil
        }
        let report = Truth(mode: mode.rawValue, root: root.path, account: String(account.peerId.toInt64()), rows: read, savedAway: actualAway?.shortcutId,
            savedGreeting: actualGreeting?.shortcutId, expectedAwayName: selection.0, expectedGreetingName: selection.1,
            expectedAwayId: selection.2, expectedGreetingId: selection.3,
            persistedCloudMessages: cloud.reduce(0) { $0 + $1.count }, persistedLocalMessages: locals.count, remoteRows: remoteRows,
            hours: HoursTruth(actualHours), schedule: schedule,
            expectedOutsideRowAtOpen: mode.specifiesHours ? (actualHours != nil || actualAway?.schedule == .outsideWorkingHours) : nil,
            selectedAwayPreviewCharacters: selectedAway?.text.count, selectedGreetingPreviewCharacters: selectedGreeting?.text.count)
        let encoder = JSONEncoder(); encoder.outputFormatting = [.prettyPrinted, .sortedKeys]
        let manifest = run.appendingPathComponent("shortcut-truth.json")
        try encoder.encode(report).write(to: manifest, options: .atomic)
        print("BIZSHORTCUT_QA_MANIFEST \(manifest.path)")
    }
    func testCreateDisposableProfile() throws {
        let env = ProcessInfo.processInfo.environment
        guard env["TG_BIZSHORTCUT_QA_HEADLESS"] == "1", env["TG_BIZSHORTCUT_QA_NATIVE"] == nil else { throw XCTSkip("headless-only fixture writer is opt-in") }
        guard let raw = env["TG_BIZSHORTCUT_QA_MODE"], let mode = Mode(rawValue: raw) else { throw refuse("badHeadlessMode") }
        try withFreshDisposableProfile(mode: mode, headless: true) { _, _, _ in }
    }
    // A native full-app test may call this from its XCTest process and host its page on this
    // exact Account. The standalone writer intentionally does NOT mount an app/page.
    private func withFreshDisposableProfile(mode: Mode, headless: Bool, use: (Account, URL, URL) throws -> Void) throws {
        try requireIsolatedNetwork()
        // Run only under OS-enforced external-egress isolation and private HOME/XDG/keyring, one fresh process per mode.
        let run = FileManager.default.temporaryDirectory.appendingPathComponent("tg-bizshortcut-qa-" + UUID().uuidString)
        let root = run.appendingPathComponent("profile"), fixtures = run.appendingPathComponent("fixtures")
        try FileManager.default.createDirectory(at: fixtures, withIntermediateDirectories: true)
        try FileManager.default.setAttributes([.posixPermissions: 0o700], ofItemAtPath: run.path)
        let usual = Platform.current, delay = MediaBox.migrationDelay
        if headless { Platform.install(Platform.headless()) }
        MediaBox.migrationDelay = 0; ApiEnvironment.ownFolder = root
        defer { ApiEnvironment.ownFolder = nil; MediaBox.migrationDelay = delay; if headless { Platform.install(usual) } }
        let opened = try StartFolder(root, warn: { print("QA folder: \($0)") })
        let shared = StartAccounts.open(opened, encryption: try XCTUnwrap(opened.encryption), usesTestServers: true)
        let proxy = ProxyServerSettings(host: "127.0.0.1", port: 9, connection: .socks5(username: nil, password: nil))
        completed(updateProxySettingsInteractively(accountManager: shared.accountManager) { _ in ProxySettings(enabled: true, servers: [proxy], activeServer: proxy, useForCalls: false) })
        let accounts = try XCTUnwrap(shared.openAccounts)
        let work = DisposableSet(); defer { work.dispose() }
        work.add(accounts.signIns.start(next: { request in
            if let account = request?.account { OfflineAccountSeed.run(fixtures.path, account: account, accounts: accounts, accountManager: shared.accountManager, folder: root.path) }
        }))
        accounts.start()
        let account = try XCTUnwrap(try first(accounts.states |> map { $0.primary } |> filter { $0 != nil }))
        try seedAndVerify(account: account, mode: mode, run: run, root: root)
        print("BIZSHORTCUT_QA_PROFILE \(root.path)")
        try use(account, run, root) // account remains open here
    }
    // Native host integration only; not a geometry result. The host supplies its real Platform
    // and captures both pages at normal + narrow widths in day + night on BOTH app revisions.
    // Wait for the selected top message's FIRST sentinel (not an extra row), scope to message-preview,
    // record row/title/preview/adjacent bounds and actual source text, and compare two-line
    // truncation, non-overlap, cut-off and screenshots. LAST need not be visible on a truncated row.
    func exerciseMountedLongSelectedPreviews(
        mountAndMeasureAwayThenGreeting: (Account, URL) throws -> Void
    ) throws {
        guard ProcessInfo.processInfo.environment["TG_BIZSHORTCUT_QA_MODE"] == Mode.longSelected.rawValue else {
            throw XCTSkip("opt into the exact isolated geometry mode")
        }
        try withFreshDisposableProfile(mode: .longSelected, headless: false) { account, _, root in
            try mountAndMeasureAwayThenGreeting(account, root)
        }
    }

    // Test-host integration seam, intentionally NOT an XCTest test by itself. A future full-app
    // test in this target supplies both callbacks. mount opens Away once on this *exact* account;
    // assertMountedOutsideRow waits for accessibility/layout and checks the same window, page,
    // draft, actual row ID and expected visibility after each phase. It must not refresh/navigate.
    // The writer's one-shot manifest (or writing a live DB from a second process) cannot prove this.
    func exerciseMountedOutsideRow(
        savedOutside: Bool,
        mount: (Account, URL) throws -> Void,
        assertMountedOutsideRow: (_ phase: String, _ shouldBeVisible: Bool) throws -> Void
    ) throws {
        let mode: Mode = savedOutside ? .savedOutsideNoHours : .hoursAbsent
        guard ProcessInfo.processInfo.environment["TG_BIZSHORTCUT_QA_MODE"] == mode.rawValue else {
            throw XCTSkip("opt into the exact isolated mounted-page mode")
        }
        try withFreshDisposableProfile(mode: mode, headless: false) { account, _, root in
            try mount(account, root)
            try assertMountedOutsideRow("initial-nil", savedOutside)
            let engine = TelegramEngine(account: account)
            for phase in ["present", "nil-again"] {
                let hours = phase == "present" ? self.sampleHours() : nil
                let modified = try self.first(account.postbox.transaction { t -> Bool in
                    guard account.testingEnvironment, account.peerId == self.selfId,
                          let auth = t.getState() as? AuthorizedAccountState, auth.isTestingEnvironment, auth.peerId == self.selfId,
                          let before = t.getPeerCachedData(peerId: self.selfId) as? CachedUserData,
                          let away = before.awayMessage, away.shortcutId == 101,
                          (away.schedule == .outsideWorkingHours) == savedOutside,
                          before.businessHours == (phase == "present" ? nil : self.sampleHours()) else { return false }
                    t.updatePeerCachedData(peerIds: [self.selfId]) { _, existing in
                        guard let existing = existing as? CachedUserData else { return existing }
                        return existing.withUpdatedBusinessHours(hours)
                    }
                    return true
                })
                guard modified else { throw self.refuse("liveFixtureRefused") }
                let cached = try XCTUnwrap(try self.first(account.postbox.transaction { t in
                    t.getPeerCachedData(peerId: self.selfId) as? CachedUserData
                }))
                let observed = try self.first(engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessHours(id: self.selfId)))
                guard cached.businessHours == hours, observed == hours else { throw self.refuse("liveFixtureReadbackMismatch") }
                try assertMountedOutsideRow(phase, hours != nil || savedOutside)
            }
        }
    }
#if DEBUG

    // Native host integration DRAFT. Add this file alone to TelegramHost/Tests/TelegramTests
    // of the exact app checkout, never to Sources or the product PR.
    // Requires DEBUG, genuine LinuxServices + LoomDesktopHost and a private native X11 session.
    func testNativeMountedBusinessFixture() throws {
        let env = ProcessInfo.processInfo.environment
        guard env["TG_BIZSHORTCUT_QA_NATIVE"] == "1", env["TG_BIZSHORTCUT_QA_HEADLESS"] == nil else { throw XCTSkip("native QA is opt-in only") }
        guard Thread.isMainThread, let rawMode = env["TG_BIZSHORTCUT_QA_MODE"], let mode = Mode(rawValue: rawMode),
              [.hoursAbsent, .savedOutsideNoHours, .longSelected].contains(mode),
              let kind = env["TG_BIZSHORTCUT_QA_KIND"], ["away", "greetings"].contains(kind),
              mode == .longSelected || kind == "away",
              let width = env["TG_BIZSHORTCUT_QA_WIDTH"].flatMap(Int.init), [780, 1200].contains(width),
              let theme = env["TG_BIZSHORTCUT_QA_THEME"], ["day", "night"].contains(theme),
              let sandboxPath = env["TG_BIZSHORTCUT_QA_SANDBOX"] else { throw refuse("badNativeArguments") }
        let sandbox = URL(fileURLWithPath: sandboxPath, isDirectory: true).standardizedFileURL
        let home = sandbox.appendingPathComponent("home"), proof = sandbox.appendingPathComponent("proof")
        let root = sandbox.appendingPathComponent("profile"), sample = sandbox.appendingPathComponent("sample")
        guard sandbox.path.hasPrefix("/"), sandbox.lastPathComponent.hasPrefix("tg-biz-native-"),
              sandbox.resolvingSymlinksInPath().path == sandbox.path,
              env["HOME"] == home.path,
              env["XDG_CONFIG_HOME"] == home.appendingPathComponent("config").path,
              env["XDG_DATA_HOME"] == home.appendingPathComponent("data").path,
              env["XDG_CACHE_HOME"] == home.appendingPathComponent("cache").path,
              env["XDG_RUNTIME_DIR"] == home.appendingPathComponent("runtime").path,
              env["TMPDIR"] == sandbox.appendingPathComponent("tmp").path,
              !FileManager.default.fileExists(atPath: root.path),
              try FileManager.default.contentsOfDirectory(atPath: proof.path).isEmpty,
              try FileManager.default.contentsOfDirectory(atPath: sample.path).isEmpty else { throw refuse("unsafeNativeSandbox") }
        for dir in [sandbox, home, proof, sample, home.appendingPathComponent("config"), home.appendingPathComponent("data"),
                    home.appendingPathComponent("cache"), home.appendingPathComponent("runtime"), sandbox.appendingPathComponent("tmp")] {
            let attrs = try FileManager.default.attributesOfItem(atPath: dir.path)
            guard dir.resolvingSymlinksInPath().path == dir.path, attrs[.type] as? FileAttributeType == .typeDirectory,
                  (attrs[.posixPermissions] as? NSNumber)?.intValue == 0o700,
                  (attrs[.ownerAccountID] as? NSNumber)?.uint32Value == getuid() else { throw refuse("nonPrivateNativeSandbox") }
        }
        // /proc/self/net/dev is the calling process's namespace, not a sysfs mount inherited
        // from the host. Independent launcher must also prove a separate loopback-only netns.
        let procNet = try String(contentsOfFile: "/proc/self/net/dev", encoding: .utf8)
        let links = procNet.split(separator: "\n").dropFirst(2).compactMap { $0.split(separator: ":").first?.trimmingCharacters(in: .whitespaces) }
        guard links == ["lo"] else { throw refuse("refusingNonIsolatedNetwork") }

        PlatformAllocator.shareFewPools()
        LinuxServices.install(options: StartServices.options())
        _ = StartSound.install()
        let program = try LoomHostProgram(["--size", "\(width)x800"], size: CGSize(width: width, height: 800))
        LinuxPlatform.install(searchProvider: (busName: StartSearch.busName, objectPath: StartSearch.objectPath))
        LoomHostProgram.filmEncoders = StartServices.filmEncoders()
        let start = try TelegramStart(folder: root, size: program.size, isDark: theme == "night", usesTestServers: true, warn: { print("BIZ_NATIVE_WARN \($0)") })
        defer { start.finish() }

        func settle(_ seconds: TimeInterval, _ ready: () -> Bool) -> Bool {
            let deadline = Date().addingTimeInterval(seconds)
            while !ready() {
                if Date() >= deadline { return false }
                RunLoop.main.run(until: Date().addingTimeInterval(0.02))
            }
            return true
        }
        guard settle(60, { start.app != nil }) else { throw refuse("nativeStartLockedOrUnavailable") }
        let app = try XCTUnwrap(start.app)
        // No real peer or credential. Set local refusal proxy before account starts; OS netns
        // isolation is the actual authority. Standard OfflineAccountSeed remains unchanged.
        let proxy = ProxyServerSettings(host: "127.0.0.1", port: 9, connection: .socks5(username: nil, password: nil))
        completed(updateProxySettingsInteractively(accountManager: app.shared.accountManager) { _ in
            ProxySettings(enabled: true, servers: [proxy], activeServer: proxy, useForCalls: false)
        })
        start.start(sample: sample.path)
        guard settle(90, { app.context?.panes != nil }) else { throw refuse("nativeSyntheticAccountNotReady") }
        let context = try XCTUnwrap(app.context)
        let account = context.account
        guard account.peerId == selfId, account.testingEnvironment else { throw refuse("nativeSyntheticAccountMismatch") }
        // Seed the already-running full app's exact Account. No separate DB writer/reopen,
        // fake engine, overridden documents, injected host source or localhost write server.
        try seedAndVerify(account: account, mode: mode, run: proof, root: root)

        let seedTruth = try JSONDecoder().decode(Truth.self, from: Data(contentsOf: proof.appendingPathComponent("shortcut-truth.json")))
        let fixtureSelf = try XCTUnwrap(try first(account.postbox.transaction { t in t.getPeer(account.peerId) as? TelegramUser }))
        let fixtureTitle = [fixtureSelf.firstName, fixtureSelf.lastName].compactMap { $0 }.joined(separator: " ")
        guard !fixtureTitle.isEmpty else { throw refuse("missingSyntheticSelfTitle") }
        let savedOutside = mode == .savedOutsideNoHours
        let phases = mode == .longSelected ? ["selected"] : ["initial", "present", "nil-again"]
        var phaseIndex = 0, page: LoomScreenController?, initialDraft: Value?, initialChanged: Value?
        var failure: Error?, complete = false, waitingForCapture = false, busy = false
        var mountedOnce = false
        var deadline = Date().addingTimeInterval(60)
        var stable = 0
        var captureNonce: String? = nil
        var mutationBegan: UInt64? = nil, readbackAt: UInt64? = nil
        let widthValue = width, isDark = theme == "night"
        let expectId = kind == "away" ? 101 : 201
        let previewKind = kind == "away" ? "AWAY" : "GREETING"
        let expectedCount = kind == "away" ? 3 : 2
        let title = "Business Fixture QA"
        func field(_ value: Value?, _ key: String) -> Value? {
            guard case let .record(r)? = value else { return nil }
            return r[key]
        }
        func stop(_ timer: Foundation.Timer, _ error: Error? = nil) {
            timer.invalidate()
            failure = error
            complete = error == nil && phaseIndex == phases.count
            start.window.close()
        }
        func applyHours(_ hours: TelegramBusinessHours?, previous: TelegramBusinessHours?) throws {
            let changed = try first(account.postbox.transaction { t -> Bool in
                guard account.testingEnvironment, account.peerId == self.selfId,
                      let auth = t.getState() as? AuthorizedAccountState, auth.isTestingEnvironment, auth.peerId == self.selfId,
                      let old = t.getPeerCachedData(peerId: self.selfId) as? CachedUserData,
                      old.businessHours == previous, let away = old.awayMessage, away.shortcutId == 101,
                      (away.schedule == .outsideWorkingHours) == savedOutside else { return false }
                t.updatePeerCachedData(peerIds: [self.selfId]) { _, existing in
                    guard let cached = existing as? CachedUserData else { return existing }
                    return cached.withUpdatedBusinessHours(hours)
                }
                return true
            })
            guard changed else { throw refuse("nativeHoursMutationRefused") }
            let raw = try XCTUnwrap(try first(account.postbox.transaction { t in
                t.getPeerCachedData(peerId: self.selfId) as? CachedUserData
            }))
            let engine = context.engine
            let observed = try first(engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessHours(id: selfId)))
            let away = try first(engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessAwayMessage(id: selfId)))
            let greeting = try first(engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessGreetingMessage(id: selfId)))
            guard raw.businessHours == hours, observed == hours, raw.awayMessage == away,
                  raw.greetingMessage == greeting, away?.shortcutId == 101, greeting?.shortcutId == 201,
                  (away?.schedule == .outsideWorkingHours) == savedOutside else { throw refuse("nativeLiveReadbackMismatch") }
        }
        func rect(_ row: [String: Any]) throws -> CGRect {
            let f = try XCTUnwrap(row["frame"] as? [Int])
            guard f.count == 4, f[2] > 0, f[3] > 0 else { throw refuse("badNativeGeometry") }
            return CGRect(x: f[0], y: f[1], width: f[2], height: f[3])
        }
        func boundsArray(_ r: CGRect) -> [Double] { [r.minX, r.minY, r.width, r.height].map { Double($0) } }
        func capture(_ view: LoomView, phase: String, hasHours: Bool, outside: Bool?, shortcut: Value, nonce: String) throws {
            let mounted = try XCTUnwrap(page)
            guard app.currentPage === mounted, mounted.loomView === view else { throw refuse("nativeCaptureNotCurrentPage") }
            let rows = view.inspectionRows()
            let preview = try XCTUnwrap(view.element(id: "message-preview"))
            let matches = rows.filter { ($0["id"] as? String) == "message-preview" && ($0["visible"] as? Bool) == true }
            guard matches.count == 1, let rendered = matches.first, view.automationVisible(preview),
                  preview.style.lineLimit == 2, view.theme.isDark == isDark else { throw refuse("nativePreviewOrThemeMismatch") }
            let previewPath = try XCTUnwrap(rendered["path"] as? String)
            let row = try XCTUnwrap(rows.filter {
                guard ($0["id"] as? String) == "message", let p = $0["path"] as? String else { return false }
                return previewPath.hasPrefix(p + ".")
            }.max { ($0["path"] as? String ?? "").count < ($1["path"] as? String ?? "").count })
            let rowPath = try XCTUnwrap(row["path"] as? String)
            let children = rows.filter { ($0["path"] as? String)?.hasPrefix(rowPath + ".") == true && ($0["visible"] as? Bool) == true }
            let expectedTitle = fixtureTitle
            guard field(shortcut, "title")?.asString == expectedTitle else { throw refuse("wrongSyntheticSelfTitle") }
            let titleRow = try XCTUnwrap(children.first { ($0["text"] as? String) == expectedTitle })
            let countRow = try XCTUnwrap(children.first { ($0["text"] as? String) == String(expectedCount) })
            let rowRect = try rect(row), previewRect = try rect(rendered), titleRect = try rect(titleRow), countRect = try rect(countRow)
            let tolerance = rowRect.insetBy(dx: -2, dy: -2)
            guard tolerance.contains(previewRect), tolerance.contains(titleRect), tolerance.contains(countRect),
                  previewRect.intersection(titleRect).isEmpty, previewRect.intersection(countRect).isEmpty,
                  titleRect.intersection(countRect).isEmpty else { throw refuse("nativePreviewOverlapsOrEscapesRow") }
            // A present but malformed flag is not an absent flag. These are document
            // coordinates, compared with the same view that emitted inspectionRows().
            for (node, frame) in [(rendered, previewRect), (titleRow, titleRect), (countRow, countRect)] {
                if let clipped = node["clippedBy"] {
                    guard let clips = clipped as? [String], clips.isEmpty else { throw refuse("nativeElementClipped") }
                }
                if let flag = node["offscreen"] {
                    guard let offscreen = flag as? Bool, !offscreen else { throw refuse("nativeElementOffscreen") }
                }
                guard view.visibleRect.contains(frame) else { throw refuse("nativeElementOutsideViewport") }
            }
            let measured = rendered["measurement"] as? [String: Any]
            let modelPreviewText = field(field(shortcut, "preview"), "text")?.asString
            let elementPreviewText = preview.style.text
            if mode == .longSelected {
                // The seed is plain ASCII with no attributes, media or newlines. The pinned
                // ChatListPreviewText.loomModel + spans path has no permitted text shortening.
                // Match every character including both sentinels, not a long-looking prefix.
                let expected = selectedText(previewKind) + " #1"
                guard modelPreviewText == expected, elementPreviewText == expected else {
                    throw refuse("nativeSelectedPreviewTextMismatch")
                }
                // Inspector measurement.lines is the configured lineLimit, and truncated
                // predicts truncation. Independently review actual native pixels; no painted
                // two-line claim follows from these properties alone.
                guard (measured?["lines"] as? Int) == 2,
                      (measured?["truncated"] as? Bool) == true else { throw refuse("nativeLongSelectedPreviewDidNotTruncate") }
            }
            guard let png = view.snapshotPNG(scale: 1), png.count > 500 else { throw refuse("nativeDocumentSnapshotMissing") }
            let tree = try JSONSerialization.data(withJSONObject: rows, options: [.prettyPrinted, .sortedKeys])
            try tree.write(to: proof.appendingPathComponent(phase + "-inspection.json"), options: .atomic)
            try png.write(to: proof.appendingPathComponent(phase + "-document.png"), options: .atomic)
            let fields: [String: Any] = [
                "mode": rawMode, "phase": phase, "kind": kind, "theme": theme, "width": widthValue, "nonce": nonce,
                "mutationBeganMonotonicNs": mutationBegan.map { String($0) as Any } ?? NSNull(),
                "rawEngineReadbackMonotonicNs": readbackAt.map { String($0) as Any } ?? NSNull(),
                "readyMonotonicNs": String(DispatchTime.now().uptimeNanoseconds),
                "pid": ProcessInfo.processInfo.processIdentifier, "selectedId": expectId, "count": expectedCount,
                "windowIdentity": String(describing: ObjectIdentifier(start.window)),
                "pageIdentity": String(describing: ObjectIdentifier(try XCTUnwrap(page))),
                "hasHours": hasHours, "outsideRowShown": outside.map { $0 as Any } ?? NSNull(),
                "previewTextCharacters": elementPreviewText.count, "previewLineLimit": preview.style.lineLimit,
                "modelPreviewText": mode == .longSelected ? (modelPreviewText.map { $0 as Any } ?? NSNull()) : NSNull(),
                "elementPreviewText": mode == .longSelected ? elementPreviewText as Any : NSNull(),
                "inspectorEstimatedTruncation": measured?["truncated"] as Any? ?? NSNull(),
                "currentPageConfirmed": true, "previewGeometryConfirmed": true,
                "windowRootBounds": boundsArray(start.window.root.bounds),
                "mountedPageBounds": boundsArray(mounted.view.bounds),
                "documentBounds": boundsArray(view.bounds), "documentVisibleRect": boundsArray(view.visibleRect),
                "previewClippedBy": rendered["clippedBy"] ?? [],
                "previewOffscreen": rendered["offscreen"] ?? false,
                "row": row, "preview": rendered, "title": titleRow, "countRow": countRow
            ]
            // Marker last: the isolated launcher captures the visible native window from X11,
            // writes the exact phase acknowledgement, then this test may change state.
            let marker = try JSONSerialization.data(withJSONObject: fields, options: [.prettyPrinted, .sortedKeys])
            try marker.write(to: proof.appendingPathComponent(phase + ".ready.json"), options: .atomic)
        }
        let timer = Foundation.Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { tick in
            guard !busy else { return }
            busy = true; defer { busy = false }
            do {
                guard Date() < deadline else { throw self.refuse("nativePhaseTimeout") }
                guard start.app === app, app.context === context, context.account === account else { throw self.refuse("nativeAccountOrAppReplaced") }
                if page == nil {
                    let host = try XCTUnwrap(app.show("business.message", state: ["kind": .string(kind)]))
                    page = try XCTUnwrap((host as? LoomScreenModal)?.screen ?? host as? LoomScreenController)
                    return
                }
                let mounted = try XCTUnwrap(page)
                guard app.currentPage === mounted else {
                    stable = 0
                    if mountedOnce { throw self.refuse("nativeCurrentPageReplaced") }
                    return // initial navigation has not yet finished
                }
                mountedOnce = true
                guard mounted.screenId == "business.message", let view = mounted.loomView,
                      mounted.window === start.window, start.window.isVisible, !view.visibleRect.isEmpty else { stable = 0; return }
                let phase = phases[phaseIndex], hasHours = mode == .longSelected ? seedTruth.hours.hasHours : phase == "present"
                if waitingForCapture {
                    let ack = proof.appendingPathComponent(phase + ".ack")
                    guard let nonce = captureNonce, let reply = try? String(contentsOf: ack, encoding: .utf8), reply == phase + ":" + nonce else { return }
                    // Ack is meaningful only if the independent X11 driver has produced its
                    // phase PNG in the private proof directory; the driver also checks geometry.
                    let native = proof.appendingPathComponent(phase + "-native.png")
                    guard let size = try FileManager.default.attributesOfItem(atPath: native.path)[.size] as? NSNumber,
                          size.intValue > 1000 else { throw self.refuse("nativeWindowFrameNotCaptured") }
                    phaseIndex += 1; waitingForCapture = false; stable = 0; captureNonce = nil
                    if phaseIndex == phases.count { stop(tick); return }
                    let next = phases[phaseIndex]
                    mutationBegan = DispatchTime.now().uptimeNanoseconds
                    try applyHours(next == "present" ? self.sampleHours() : nil, previous: next == "present" ? nil : self.sampleHours())
                    readbackAt = DispatchTime.now().uptimeNanoseconds
                    deadline = Date().addingTimeInterval(60)
                    return
                }
                let data = view.runtime.value(of: "data")
                let candidate = view.runtime.value(of: "currentMessage")
                let message = candidate != nil && candidate != .null ? candidate : data
                guard field(data, "hasHours") == .bool(hasHours),
                      field(message, "hasHours") == .bool(hasHours),
                      let selected = field(message, "shortcut"), field(selected, "id") == .int(expectId),
                      field(selected, "count") == .int(expectedCount),
                      let draft = view.runtime.value(of: "draft"), field(draft, "enabled") == .bool(true),
                      field(draft, "shortcutId") == .int(expectId), let changed = view.runtime.value(of: "changed"),
                      changed == .bool(false), view.element(id: "message-preview") != nil else { stable = 0; return }
                let outside: Bool? = mode == .longSelected ? nil : hasHours || savedOutside
                if let outside {
                    let id = "schedule_outside"
                    let actual = view.element(id: id)
                    if outside {
                        guard let actual, view.automationVisible(actual) else { stable = 0; return } // no off-screen proxy claim
                    } else {
                        guard actual == nil || actual?.style.hidden == true else { stable = 0; return }
                    }
                    guard field(draft, "schedule") == .string(savedOutside ? "outside" : "custom") else { throw self.refuse("nativeOpeningScheduleChanged") }
                }
                if let firstDraft = initialDraft {
                    guard draft == firstDraft, changed == initialChanged else { throw self.refuse("nativeDraftChangedDuringHoursRead") }
                } else {
                    initialDraft = draft; initialChanged = changed
                }
                stable += 1
                guard stable >= 3 else { return } // let native host paint/layout, but screenshots remain the real gate
                let nonce = UUID().uuidString
                try capture(view, phase: phase, hasHours: hasHours, outside: outside, shortcut: selected, nonce: nonce)
                captureNonce = nonce
                waitingForCapture = true; deadline = Date().addingTimeInterval(30)
            } catch { stop(tick, error) }
        }
        defer { timer.invalidate() }
        let finished = try program.run(start.window, title: title)
        if let failure { throw failure }
        guard finished, complete, phaseIndex == phases.count else { throw refuse("nativeHostEndedBeforeProof") }
        try Data("complete\n".utf8).write(to: proof.appendingPathComponent("native-complete.txt"), options: .atomic)
    }
#endif
}
#endif
