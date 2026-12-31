// 39e8 STOCK-ONLY private inert native route QA; future candidate requires separately reviewed admission.
// V2 private QA draft (separate from V1); no UI, runtime or network evidence by itself.
// Public engine substitute: TelegramMessenger/Telegram-iOS f60d4c2546c93fd5fd5e303bdcbb4e7c66a5f61a.
// QA-only draft. Never include in product PR. Compile against authorized exact dependency,
// or disclosed pinned public substitute, in an isolated scratch checkout only.
#if os(Linux)
import ChatCore
import ChatUI
import ChatModeTypes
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
        if mode == .saved { return [Cloud(id: 301, name: "qa_quote", count: 2, text: "QA ORDINARY QUOTE")] + rows }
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
#if DEBUG

    // Native host integration DRAFT. Add this file alone to TelegramHost/Tests/TelegramTests
    // of the exact app checkout, never to Sources or the product PR.
    // Requires DEBUG, genuine LinuxServices + LoomDesktopHost and a private native X11 session.
    func testNativeBusinessRoutes() throws {
        let env = ProcessInfo.processInfo.environment
        guard env["TG_BIZSHORTCUT_QA_NATIVE"] == "1", env["TG_BIZSHORTCUT_QA_HEADLESS"] == nil else { throw XCTSkip("native QA is opt-in only") }
        guard Thread.isMainThread, let rawMode = env["TG_BIZSHORTCUT_QA_MODE"], let mode = Mode(rawValue: rawMode),
              mode == .saved,
              let kind = env["TG_BIZSHORTCUT_QA_KIND"], ["away", "greetings", "quickreplies"].contains(kind),
              let width = env["TG_BIZSHORTCUT_QA_WIDTH"].flatMap(Int.init), width == 1200,
              let theme = env["TG_BIZSHORTCUT_QA_THEME"], theme == "day",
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

        // Extension body inserted immediately after the same stock seedAndVerify call on both sides.
        let truth = try JSONDecoder().decode(Truth.self, from: Data(contentsOf: proof.appendingPathComponent("shortcut-truth.json")))
        let targetID: Int32 = kind == "away" ? 101 : kind == "greetings" ? 201 : 301
        let chosen = try XCTUnwrap(truth.rows.first { $0.id == targetID })
        let perk = kind == "away" ? "away_message" : kind == "greetings" ? "greeting_message" : "quick_replies"
        let quick = kind == "quickreplies"
        let pageID = quick ? "business.quickreplies" : "business.message"
        let editorKind: ChatCustomContentsKind = quick ? .quickReplyMessageInput(shortcut: chosen.name) : kind == "away" ? .awayMessageInput : .greetingMessageInput
        let control = quick ? chosen.name : "message"
        let expectedIDs = (1...chosen.count).map { targetID * 100 + Int32($0) }
        let expectedTexts = (1...chosen.count).map { i in String(chosen.text.dropLast(2)) + "#\(i)" }
        guard chosen.text.hasSuffix("#1"), expectedTexts.first == chosen.text else { throw refuse("invalidFixtureText") }
        let savedAway = try first(context.engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessAwayMessage(id: selfId)))
        let savedGreeting = try first(context.engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessGreetingMessage(id: selfId)))
        let savedHours = try first(context.engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessHours(id: selfId)))
        guard savedAway?.shortcutId == 101, savedGreeting?.shortcutId == 201 else { throw refuse("invalidSeed") }
        var promo = PremiumPromoConfiguration.defaultValue
        promo.premiumProductOptions = [.init(isCurrent: false, months: 1, currency: "USD", amount: 100, botUrl: "", transactionId: nil, availableForUpgrade: false, storeProductId: nil)]
        let fixturePromo = promo
        let seeded = try first(account.postbox.transaction { t -> Bool in
            guard let auth = t.getState() as? AuthorizedAccountState, auth.isTestingEnvironment, auth.peerId == self.selfId,
                  let value = PreferencesEntry(fixturePromo) else { return false }
            t.setPreferencesEntry(key: PreferencesKeys.premiumPromo, value: value); return true
        })
        guard seeded, try first(account.postbox.transaction { $0.getPreferencesEntry(key: PreferencesKeys.premiumPromo)?.get(PremiumPromoConfiguration.self) }) == fixturePromo,
              try first(context.engine.data.get(TelegramEngine.EngineData.Item.Configuration.PremiumPromo())) == fixturePromo else { throw refuse("promoReadback") }
        func field(_ v: Value?, _ k: String) -> Value? { guard case let .record(r)? = v else { return nil }; return r[k] }
        func documents(_ root: LoomHostView) -> [LoomView] { ((root as? LoomView).map { [$0] } ?? []) + root.subviews.flatMap(documents) }
        func visible(_ v: LoomView) -> Bool { v.window === start.window && !v.isHiddenOrHasHiddenAncestor && !v.visibleRect.isEmpty }
        // Same renderer inspection + window hit-test as StartPages; require the primary onTap,
        // not an offscreen element, disabled preview label, sibling, or section with repeated ID.
        typealias Hit = (id: String, path: String, x: Int, y: Int, view: LoomView, tap: () -> Bool)
        func hit(_ p: LoomScreenController, ids: Set<String>) throws -> Hit? {
            var hits = [Hit]()
            for v in documents(p.view).filter(visible) {
                for r in v.inspectionRows() {
                    guard let id = r["id"] as? String, ids.contains(id), r["visible"] as? Bool == true, r["disabled"] as? Bool != true,
                          let path = r["path"] as? String, let box = r["frame"] as? [Int], box.count == 4, box[2] > 0, box[3] > 0,
                          let e = v.element(atPath: path), !e.style.disabled, e.style.onTap != nil, v.automationVisible(e), v.automationTapProblem(e) == nil else { continue }
                    let frame = CGRect(x: box[0], y: box[1], width: box[2], height: box[3]).intersection(v.visibleRect)
                    guard !frame.isNull, !frame.isEmpty else { continue }
                    var found: Hit?
                    for fx in [0.5, 0.25, 0.75, 0.05, 0.95] as [CGFloat] {
                        for fy in [0.5, 0.25, 0.75] as [CGFloat] {
                            let local = CGPoint(x: frame.minX + fx * frame.width, y: frame.minY + fy * frame.height), point = v.convert(local, to: nil)
                            guard start.window.root.hitTest(point) === v, v.interactiveElement(at: local) === e else { continue }
                            found = (id, path, Int(point.x), Int(point.y), v, { v.automationTap(e, at: local) }); break
                        }; if found != nil { break }
                    }
                    if let found { hits.append(found) }
                }
            }
            guard hits.count <= 1 else { throw refuse("ambiguousVisibleAction") }; return hits.first
        }
        func checkSettings() throws {
            let raw = try XCTUnwrap(try first(account.postbox.transaction { $0.getPeerCachedData(peerId: self.selfId) as? CachedUserData }))
            guard raw.awayMessage == savedAway, raw.greetingMessage == savedGreeting, raw.businessHours == savedHours,
                  try first(context.engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessAwayMessage(id: selfId))) == savedAway,
                  try first(context.engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessGreetingMessage(id: selfId))) == savedGreeting,
                  try first(context.engine.data.get(TelegramEngine.EngineData.Item.Peer.BusinessHours(id: selfId))) == savedHours else { throw refuse("settingsMutated") }
            let list = try first(context.engine.accountData.shortcutMessageList(onlyRemote: false) |> filter { !$0.isLoading })
            guard list.items.map({ Row(id: $0.id, name: $0.shortcut, count: $0.totalCount, messageId: $0.topMessage.id.id, text: $0.topMessage._asMessage().text) }) == truth.rows else { throw refuse("shortcutsMutated") }
            let unchanged = try first(account.postbox.transaction { t in
                zip(expectedIDs, expectedTexts).allSatisfy { id, text in
                    let m = t.getMessage(MessageId(peerId: self.selfId, namespace: Namespaces.Message.QuickReplyCloud, id: id)); return m?.threadId == Int64(targetID) && m?.text == text
                }
            }); guard unchanged else { throw refuse("editorMessagesMutated") }
        }
        // A fresh isolated process for each branch. app.show is allowed ONCE, only for this
        // bootstrap; the hub input naming matches SettingsRootActions (not snake case).
        var hub: LoomScreenController?, parent: LoomScreenController?, editor: LoomScreenController?
        var atOpen: [Value]?, phase = 0, sentNonce: String?, failure: Error?, busy = false, stable = 0
        var deadline = Date().addingTimeInterval(90)
        let phases = ["hub", "parent", "editor", "returned"]
        func ident(_ obj: AnyObject) -> String { String(describing: ObjectIdentifier(obj)) }
        func parentState(_ v: LoomView) -> [Value]? {
            if quick {
                guard let src = v.runtime.value(of: "source"), let items = src.asList,
                      items.count == truth.rows.count, zip(items,truth.rows).allSatisfy({ item, row in
                          field(item,"id") == (row.id.map { Value.int(Int($0)) } ?? .null) && field(item,"shortcut") == .string(row.name) && field(item,"total") == .int(row.count) && field(field(item,"preview"),"text") == .string(row.text)
                      }), let replies = v.runtime.value(of: "replies"), field(replies,"ready") == .bool(true),
                      field(replies,"items")?.asList?.count == items.count, v.runtime.value(of:"editing") == .bool(false),
                      let row = v.element(id: chosen.name), v.automationVisible(row) else { return nil }
                return [src,replies,.bool(false)]
            }
            let data = v.runtime.value(of:"data"), current = v.runtime.value(of:"currentMessage"), message = (current == nil || current == .null) ? data : current
            guard let selected = field(message,"shortcut"), field(selected,"id") == .int(Int(targetID)), field(selected,"count") == .int(chosen.count),
                  field(field(selected,"preview"),"text") == .string(chosen.text), let draft = v.runtime.value(of:"draft"), field(draft,"enabled") == .bool(true),
                  field(draft,"shortcutId") == .int(Int(targetID)), v.runtime.value(of:"kind") == .string(kind), v.runtime.value(of:"changed") == .bool(false),
                  let preview = v.element(id:"message-preview"), v.automationVisible(preview), preview.style.text == chosen.text else { return nil }
            return [draft,selected,.bool(false)]
        }
        let timer = Foundation.Timer.scheduledTimer(withTimeInterval: 0.25, repeats: true) { t in
            guard !busy else { return }; busy = true; defer { busy = false }
            do {
                guard Date() < deadline else { throw self.refuse("routeTimeout_" + phases[phase]) }
                guard start.app === app, app.context === context, context.account === account, start.window.isVisible, LoomModals.controllers(in:start.window).isEmpty else { throw self.refuse("hostChangedOrModal") }
                if hub == nil { hub = try XCTUnwrap(app.show("premium.boarding", state:["sourceName": .string("businessStandalone")]) as? LoomScreenController); return }
                guard let h = hub, let p = app.currentPage as? LoomScreenController, p.window === start.window, let v = p.loomView, visible(v) else { stable = 0; return }
                let stage = phases[phase]; var button: Hit?; var ids: [Int32] = []; var texts: [String] = []
                switch phase {
                case 0:
                    let d = v.runtime.value(of:"data")
                    guard p === h, p.screenId == "premium.boarding", field(d,"source") == .string("business_standalone"), field(d,"isPremium") == .bool(true),
                          let periods = field(d,"periods")?.asList, periods.count == 1, field(periods[0],"months") == .int(1), field(periods[0],"amount") == .int(100), field(periods[0],"currency") == .string("USD"),
                          v.runtime.value(of:"feature") == .null else { stable = 0; return }
                    button = try hit(p,ids:[perk]); guard button != nil else { stable = 0; return }
                case 1,3:
                    guard p !== h, p.screenId == pageID, let state = parentState(v) else { stable = 0; return }
                    button = try hit(p,ids:[control]); guard button != nil else { stable = 0; return }
                    if phase == 1 { if let original = parent, original !== p { throw self.refuse("parentReplacedBeforeClick") }; parent = p; if let original = atOpen { guard state == original else { throw self.refuse("parentDriftBeforeClick") } } else { atOpen = state } }
                    else { guard parent === p, atOpen == state, editor !== p else { throw self.refuse("notOriginalPageOrState") } }
                case 2:
                    guard p !== parent, p !== h, p.screenId == "chat.screen", let binding = ChatController<StartContext>.binding(p), binding.page === p, binding.context === context,
                          binding.mode.customChatContents?.kind == editorKind, binding.chatLocation.peerId == account.peerId else { stable = 0; return }
                    let visibleMessages = binding.chatHistory.visibleItems().filter { !binding.chatHistory.visibleRect(of: $0.0).isEmpty }.compactMap { $0.0 as? any ChatHistoryMessageRow }.flatMap(\.messages).sorted { $0.id.id < $1.id.id }
                    guard visibleMessages.map({$0.id.id}) == expectedIDs, visibleMessages.map({$0.text}) == expectedTexts,
                          visibleMessages.allSatisfy({$0.id.peerId == account.peerId && $0.threadId == Int64(targetID) && $0.id.namespace == Namespaces.Message.QuickReplyCloud}) else { stable = 0; return }
                    ids = visibleMessages.map { $0.id.id }; texts = visibleMessages.map { $0.text }; if let old = editor, old !== p { throw self.refuse("editorReplaced") }; editor = p
                    button = try hit(p, ids:["bar.back","glass.back"]); guard button != nil else { stable = 0; return }
                default: throw self.refuse("invalidPhase")
                }
                stable += 1; guard stable >= 3 else { return }
                let matched = try XCTUnwrap(button)
                var renderedTexts: [String] = []
                if phase == 1 || phase == 3 {
                    let children = matched.view.inspectionRows().filter { ($0["path"] as? String)?.hasPrefix(matched.path + ".") == true && $0["visible"] as? Bool == true }
                    renderedTexts = children.compactMap { $0["text"] as? String }.filter { !$0.isEmpty }
                    let expectedTitle = (quick ? "/" + chosen.name + " " : "") + chosen.text
                    guard renderedTexts.contains(expectedTitle), renderedTexts.contains(quick ? "+\(chosen.count-1) MORE" : String(chosen.count)) else { stable = 0; return }
                }
                if let nonce = sentNonce {
                    guard (try? String(contentsOf: proof.appendingPathComponent(stage + ".ack"),encoding:.utf8)) == stage + ":" + nonce else { return }
                    if phase == 3 { try checkSettings(); phase += 1; t.invalidate(); start.window.close(); return }
                    // A fresh hit test on this same tick after independent X11 capture; do not invoke a bare handler or synthetic navigation callback.
                    phase += 1; sentNonce = nil; stable = 0; deadline = Date().addingTimeInterval(90)
                    guard matched.tap() else { throw self.refuse("activationRejected") }; return
                }
                let nonce = UUID().uuidString
                var evidence: [String:Any] = ["phase":stage,"nonce":nonce,"route":kind,"screen":p.screenId ?? "", "page": ident(p),"window":ident(start.window),"pid":ProcessInfo.processInfo.processIdentifier,"target":matched.id,"path":matched.path,"windowPoint":[matched.x,matched.y],"selectedId":Int(targetID),"count":chosen.count,"editorIds":ids,"editorTexts":texts,"width":width,"theme":theme,"rowTexts":renderedTexts]
                if phase == 0 { evidence["source"] = "business_standalone"; evidence["period"] = 1 }
                if phase == 3 { try checkSettings(); evidence["sameParentAndState"] = true; evidence["unchangedSettingsAndList"] = true }
                let trees = documents(p.view).filter(visible).map { $0.inspectionRows() }
                try JSONSerialization.data(withJSONObject: trees).write(to:proof.appendingPathComponent(stage + "-inspection.json"),options:.atomic)
                try JSONSerialization.data(withJSONObject:evidence,options:[.sortedKeys]).write(to:proof.appendingPathComponent(stage + ".ready.json"),options:.atomic)
                sentNonce = nonce
            } catch { failure = error; t.invalidate(); start.window.close() }
        }
        defer { timer.invalidate() }
        let finished = try program.run(start.window,title:"Business Fixture QA")
        if let failure { throw failure }; guard finished, phase == 4 else { throw refuse("routeIncomplete") }
        try Data("complete\n".utf8).write(to:proof.appendingPathComponent("native-complete.txt"),options:.atomic)
    }
#endif
}
#endif
