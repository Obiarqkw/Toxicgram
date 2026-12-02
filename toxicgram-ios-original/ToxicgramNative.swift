import SwiftUI
import Foundation
import Security
import UIKit
import Display
import SolidRoundedButtonNode
import AnimatedStickerNode
import TelegramAnimatedStickerNode
import CryptoKit

@objc(ToxicgramPortDelegate) final class ToxicgramPortDelegate: UIResponder, UIApplicationDelegate {
    var window: UIWindow?
    func application(_ application: UIApplication, didFinishLaunchingWithOptions launchOptions: [UIApplication.LaunchOptionsKey: Any]? = nil) -> Bool {
        let window = UIWindow(frame: UIScreen.main.bounds)
        window.rootViewController = UIHostingController(rootView: ToxicgramPort.Root())
        self.window = window
        window.makeKeyAndVisible()
        return true
    }
}

enum ToxicgramPort {

struct Profile: Decodable {
    let number: String
    let name: String
    let phone: String
    let username: String?
    let bio: String?
    let premium: Bool?
    let collectible_number: Bool?
    let collectible_username: Bool?
}
struct LoginResult: Decodable { let access_token: String; let number: String }
struct Chat: Decodable { let number: String; let name: String; let text: String; let unread: Int? }
struct Chats: Decodable { let chats: [Chat] }
struct Room: Decodable { let id: String; let title: String; let kind: String }
struct Rooms: Decodable { let rooms: [Room] }
struct Message: Decodable, Identifiable {
    let id: Int; let sender: String; let text: String; let created: Int; let name: String?
    let gift_transfer: GiftTransferNotice?
}
struct Messages: Decodable { let messages: [Message] }
struct Sent: Decodable { let id: Int; let created: Int }
struct Money: Decodable { let stars: Int; let gram_milli: Int }
struct GiftModel: Decodable { let name: String; let asset: String?; let center: Int?; let edge: Int?; let permille: Int? }
struct Collectible: Decodable {
    let title: String; let num: Int; let slug: String?; let model: GiftModel; let backdrop: GiftModel; let symbol: GiftModel
}
struct Gift: Decodable, Identifiable { let id: Int; let kind: String; let collectible: Collectible?; let transfer_version: Int? }
struct GiftTransferNotice: Decodable {
    let sender_name: String; let recipient_name: String; let collectible: Collectible?
}
struct UniqueGiftDetails: Decodable { let collectible: Collectible; let owner: Profile? }
struct TransferResult: Decodable { let ok: Bool; let gift_id: Int; let message_id: Int; let version: Int }
struct GiftList: Decodable { let received: [Gift] }
struct GiftItem: Decodable { let kind: String; let name: String; let price: Int; let upgrade_price: Int?; let active: Int; let asset: String? }
struct Catalog: Decodable { let balance: Int; let catalog: [GiftItem] }
struct Quote: Decodable { let price: Int }
struct Upgraded: Decodable { let collectible: Collectible; let balance: Int }
struct GiftSent: Decodable { let serial: String }
struct APIError: LocalizedError {
    let status: Int; let detail: String
    var errorDescription: String? { "\(status): \(detail)" }
}

enum Vault {
    static let service = "com.toxicgram.ios.session"
    static var query: [String: Any] { [kSecClass as String: kSecClassGenericPassword, kSecAttrService as String: service, kSecAttrAccount as String: "token"] }
    static func read() -> String? {
        var q = query; q[kSecReturnData as String] = true; q[kSecMatchLimit as String] = kSecMatchLimitOne
        var item: CFTypeRef?
        guard SecItemCopyMatching(q as CFDictionary, &item) == errSecSuccess, let d = item as? Data else { return nil }
        return String(data: d, encoding: .utf8)
    }
    static func save(_ token: String) throws {
        let data = Data(token.utf8)
        let attributes: [String: Any] = [kSecValueData as String: data]
        let update = SecItemUpdate(query as CFDictionary, attributes as CFDictionary)
        if update == errSecSuccess { return }
        guard update == errSecItemNotFound else { throw APIError(status: 0, detail: "Keychain error") }
        var q = query; q[kSecValueData as String] = data; q[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        guard SecItemAdd(q as CFDictionary, nil) == errSecSuccess else { throw APIError(status: 0, detail: "Keychain error") }
    }
    static func clear() { SecItemDelete(query as CFDictionary) }
}

struct API {
    static let base = "https://toxicgram-auth-production.up.railway.app"
    let token: String?
    func get<T: Decodable>(_ path: String) async throws -> T { try await request(path, method: "GET", body: nil) }
    func post<T: Decodable>(_ path: String, _ body: [String: Any]) async throws -> T { try await request(path, method: "POST", body: body) }
    func request<T: Decodable>(_ path: String, method: String, body: [String: Any]?) async throws -> T {
        guard let url = URL(string: Self.base + path) else { throw APIError(status: 0, detail: "Некорректный адрес") }
        var req = URLRequest(url: url, cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 25)
        req.httpMethod = method
        if let token { req.setValue("Bearer " + token, forHTTPHeaderField: "Authorization") }
        if let body { req.setValue("application/json", forHTTPHeaderField: "Content-Type"); req.httpBody = try JSONSerialization.data(withJSONObject: body) }
        let (data, response) = try await URLSession.shared.data(for: req)
        guard let http = response as? HTTPURLResponse else { throw APIError(status: 0, detail: "Нет ответа сервера") }
        guard (200...299).contains(http.statusCode) else {
            let object = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any]
            throw APIError(status: http.statusCode, detail: object?["detail"] as? String ?? "Ошибка сервера")
        }
        return try JSONDecoder().decode(T.self, from: data)
    }
    static func segment(_ text: String) -> String { text.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? "" }
}

@MainActor final class Session: ObservableObject {
    @Published var profile: Profile?
    @Published var busy = false
    @Published var error = ""
    var token: String? = Vault.read()
    var api: API { API(token: token) }
    func restore() async {
        guard token != nil else { return }
        busy = true; defer { busy = false }
        do { profile = try await api.get("/v1/me"); error = "" }
        catch let e as APIError where e.status == 401 { clear(); error = "Сессия истекла. Получите новый код." }
        catch { self.error = error.localizedDescription }
    }
    func login(_ number: String, _ code: String) async {
        guard !busy else { return }
        busy = true; error = ""; defer { busy = false }
        do {
            let result: LoginResult = try await API(token: nil).post("/v1/auth/verify", ["number": number.trimmingCharacters(in: .whitespacesAndNewlines), "code": code])
            let p: Profile = try await API(token: result.access_token).get("/v1/me")
            try Vault.save(result.access_token)
            token = result.access_token; profile = p
        } catch { self.error = error.localizedDescription }
    }
    func clear() { Vault.clear(); token = nil; profile = nil }
    func logout() async {
        struct OK: Decodable { let ok: Bool? }
        do { let _: OK = try await api.post("/v1/auth/logout", [:]); clear() }
        catch { self.error = error.localizedDescription }
    }
}

struct Dialog: Hashable, Identifiable {
    let id: String; let title: String; let room: Bool
    var historyPath: String { room ? "/v1/rooms/\(API.segment(id))/messages" : "/v1/chats/\(API.segment(id))/messages" }
}

struct Root: View {
    @StateObject private var session = Session()
    var body: some View {
        Group {
            if session.profile != nil { Home() }
            else { LoginScreen() }
        }.environmentObject(session).tint(.blue).task { await session.restore() }
    }
}
struct LoginScreen: View {
    @EnvironmentObject var session: Session
    @State private var number = ""
    @State private var code = ""
    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(spacing: 24) {
                    Image(systemName: "bubble.left.and.bubble.right.fill").font(.system(size: 76)).foregroundStyle(.blue)
                    Text("Toxicgram").font(.largeTitle.bold())
                    Text("Получите виртуальный номер и код в регистрационном боте Toxicgram. Поддерживаются +7, +1, +388 и NFT +888.").multilineTextAlignment(.center).foregroundStyle(.secondary)
                    VStack(spacing: 12) {
                        TextField("Виртуальный номер", text: $number).keyboardType(.phonePad).textContentType(.telephoneNumber)
                        Divider()
                        TextField("Код из бота", text: $code).keyboardType(.numberPad).textContentType(.oneTimeCode)
                    }.padding().background(.thinMaterial, in: RoundedRectangle(cornerRadius: 16))
                    if !session.error.isEmpty { Text(session.error).foregroundStyle(.red).font(.footnote) }
                    OriginalButton(title: session.busy ? "Подключение…" : "Войти", enabled: !session.busy && !number.isEmpty && code.count == 6) {
                        Task { await session.login(number, code) }
                    }.frame(height: 50)
                    if session.token != nil && !session.busy { Button("Повторить подключение") { Task { await session.restore() } } }
                }.padding(28)
            }.navigationTitle("Вход")
        }
    }
}
struct Home: View {
    var body: some View {
        TabView {
            DialogsScreen().tabItem { Label("Чаты", systemImage: "bubble.left.and.bubble.right") }
            GiftsScreen().tabItem { Label("Подарки", systemImage: "gift") }
            SettingsScreen().tabItem { Label("Настройки", systemImage: "gearshape") }
        }
    }
}
struct Avatar: View {
    let name: String
    var body: some View {
        Circle().fill(LinearGradient(colors: [.blue, .cyan], startPoint: .topLeading, endPoint: .bottomTrailing))
            .frame(width: 48, height: 48)
            .overlay(Text(String(name.prefix(1)).uppercased()).font(.title2.bold()).foregroundStyle(.white))
    }
}
struct DialogsScreen: View {
    @EnvironmentObject var session: Session
    @State private var chats: [Chat] = []
    @State private var rooms: [Room] = []
    @State private var peer = ""
    @State private var error = ""
    @State private var selected: Dialog?
    func reload() async {
        do {
            async let c: Chats = session.api.get("/v1/chats")
            async let r: Rooms = session.api.get("/v1/rooms")
            (chats, rooms) = try await (c.chats, r.rooms)
            error = ""
        } catch { if !Task.isCancelled { self.error = error.localizedDescription } }
    }
    var body: some View {
        NavigationStack {
            List {
                if !error.isEmpty { Text(error).font(.footnote).foregroundStyle(.red) }
                Section("Новый диалог") {
                    HStack {
                        TextField("@username или номер", text: $peer).textInputAutocapitalization(.never).autocorrectionDisabled()
                        Button("Открыть") {
                            let value = peer.trimmingCharacters(in: .whitespacesAndNewlines)
                            selected = Dialog(id: value, title: value, room: false)
                        }.disabled(peer.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty)
                    }
                }
                Section("Личные сообщения") {
                    ForEach(chats, id: \.number) { c in
                        NavigationLink(value: Dialog(id: c.number, title: c.name, room: false)) {
                            HStack { Avatar(name: c.name); VStack(alignment: .leading, spacing: 5) { Text(c.name).fontWeight(.semibold); Text(c.text).foregroundStyle(.secondary).lineLimit(1) }; Spacer(); if let count = c.unread, count > 0 { Text("\(count)").font(.caption.bold()).padding(7).background(.blue, in: Circle()).foregroundStyle(.white) } }
                        }
                    }
                }
                Section("Группы и каналы") {
                    ForEach(rooms, id: \.id) { r in
                        NavigationLink(value: Dialog(id: r.id, title: r.title, room: true)) { HStack { Avatar(name: r.title); Text(r.title) } }
                    }
                }
            }.listStyle(.plain).navigationTitle("Чаты")
            .navigationDestination(for: Dialog.self) { Conversation(dialog: $0) }
            .navigationDestination(item: $selected) { Conversation(dialog: $0) }
            .refreshable { await reload() }
            .task { while !Task.isCancelled { await reload(); try? await Task.sleep(for: .seconds(5)) } }
        }
    }
}
struct Conversation: View {
    @EnvironmentObject var session: Session
    let dialog: Dialog
    @State private var messages: [Message] = []
    @State private var draft = ""
    @State private var error = ""
    @State private var sending = false
    func reload() async {
        do { let result: Messages = try await session.api.get(dialog.historyPath); messages = result.messages; error = "" }
        catch { if !Task.isCancelled { self.error = error.localizedDescription } }
    }
    func send() async {
        let text = draft.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !sending, !text.isEmpty else { return }
        sending = true; defer { sending = false }
        do {
            let body: [String: Any] = dialog.room ? ["text": text] : ["recipient": dialog.id, "text": text]
            let _: Sent = try await session.api.post(dialog.room ? dialog.historyPath : "/v1/messages", body)
            if draft.trimmingCharacters(in: .whitespacesAndNewlines) == text { draft = "" }
            await reload()
        } catch { self.error = error.localizedDescription }
    }
    var body: some View {
        VStack(spacing: 0) {
            if !error.isEmpty { Text(error).foregroundStyle(.red).font(.caption).padding(5) }
            ScrollViewReader { proxy in
                ScrollView {
                    LazyVStack(spacing: 8) {
                        ForEach(messages) { m in
                            let own = m.sender == session.profile?.number
                            if let receipt = m.gift_transfer, let nft = receipt.collectible {
                                NFTReceiptCard(nft: nft, own: own, person: own ? receipt.recipient_name : receipt.sender_name, created: m.created)
                                    .id(m.id)
                            } else {
                            HStack {
                                if own { Spacer(minLength: 48) }
                                VStack(alignment: .leading, spacing: 4) {
                                    if dialog.room && !own { Text(m.name ?? m.sender).font(.caption.bold()).foregroundStyle(.blue) }
                                    Text(m.text.isEmpty ? "Вложение (просмотр пока не поддерживается)" : m.text)
                                    Text(Date(timeIntervalSince1970: Double(m.created)), style: .time).font(.caption2).foregroundStyle(.secondary)
                                }.padding(10).background(own ? Color.blue.opacity(0.17) : Color.gray.opacity(0.13), in: RoundedRectangle(cornerRadius: 17))
                                if !own { Spacer(minLength: 48) }
                            }.id(m.id)
                            }
                        }
                    }.padding(12)
                }.onChange(of: messages.last?.id) { _, value in if let value { proxy.scrollTo(value, anchor: .bottom) } }
            }
            Divider()
            HStack {
                TextField("Сообщение", text: $draft, axis: .vertical).lineLimit(1...4).padding(10).background(.thinMaterial, in: Capsule())
                Button { Task { await send() } } label: { Image(systemName: "arrow.up.circle.fill").font(.system(size: 36)) }
                    .disabled(sending || draft.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || draft.count > 4000)
            }.padding(10)
        }.navigationTitle(dialog.title).navigationBarTitleDisplayMode(.inline)
        .task { while !Task.isCancelled { await reload(); try? await Task.sleep(for: .seconds(3)) } }
    }
}
struct GiftsScreen: View {
    @EnvironmentObject var session: Session
    @State private var gifts: [Gift] = []
    @State private var catalog: [GiftItem] = []
    @State private var balance = 0
    @State private var error = ""
    @State private var selected: Gift?
    @State private var transferSelected: Gift?
    @State private var quote: Quote?
    @State private var processing = false
    func reload() async {
        guard let p = session.profile else { return }
        do {
            async let g: GiftList = session.api.get("/v1/users/\(API.segment(p.number))/gifts")
            async let c: Catalog = session.api.get("/v1/gifts?dynamic=true")
            let (giftsResult, catalogResult) = try await (g, c)
            gifts = giftsResult.received; catalog = catalogResult.catalog; balance = catalogResult.balance; error = ""
        } catch { self.error = error.localizedDescription }
    }
    func ask(_ g: Gift) async {
        do { let q: Quote = try await session.api.get("/v1/gifts/\(g.id)/upgrade"); quote = q; selected = g }
        catch { self.error = error.localizedDescription }
    }
    func upgrade(_ g: Gift, _ q: Quote) async {
        guard !processing, q.price > 0 else { return }
        processing = true; defer { processing = false; selected = nil; quote = nil }
        do { let _: Upgraded = try await session.api.post("/v1/gifts/\(g.id)/upgrade", ["expected_price": q.price, "keep_original_details": true]); await reload() }
        catch { self.error = error.localizedDescription }
    }
    var body: some View {
        NavigationStack {
            List {
                Section { Label("\(balance) Toxic Stars", systemImage: "star.fill").foregroundStyle(.orange) }
                if !error.isEmpty { Text(error).foregroundStyle(.red).font(.footnote) }
                Section("Моя коллекция · \(gifts.count)") {
                    ForEach(gifts) { g in
                        VStack(alignment: .leading, spacing: 5) {
                            if let n = g.collectible {
                                if let asset = n.model.asset { GiftArt(asset: asset).frame(width: 92, height: 92) }
                                Text("\(n.title) #\(n.num)").bold()
                                Text("\(n.model.name) · \(n.backdrop.name) · \(n.symbol.name)").font(.caption).foregroundStyle(.secondary)
                                Button("Передать подарок") { transferSelected = g }.disabled(g.transfer_version == nil || processing)
                            }
                            else {
                                if let asset = catalog.first(where: { $0.kind == g.kind })?.asset, !asset.isEmpty { GiftArt(asset: asset).frame(width: 76, height: 76) }
                                Text(catalog.first(where: { $0.kind == g.kind })?.name ?? g.kind)
                                if (catalog.first(where: { $0.kind == g.kind })?.upgrade_price ?? 0) > 0 { Button("Улучшить") { Task { await ask(g) } }.disabled(processing) }
                            }
                        }
                    }
                }
                Section("Каталог · просмотр") {
                    ForEach(catalog.filter { $0.active != 0 }, id: \.kind) { g in HStack { Text(g.name); Spacer(); Text("⭐ \(g.price)").foregroundStyle(.secondary) } }
                }
            }.navigationTitle("Подарки").task { await reload() }.refreshable { await reload() }
            .sheet(item: $transferSelected, onDismiss: { Task { await reload() } }) { gift in
                NFTTransferScreen(gift: gift).environmentObject(session)
            }
            .confirmationDialog("Улучшить за \(quote?.price ?? 0) звёзд?", isPresented: Binding(get: { selected != nil }, set: { if !$0 && !processing { selected = nil } }), titleVisibility: .visible) {
                if let g = selected, let q = quote { Button("Подтвердить") { Task { await upgrade(g, q) } } }
                Button("Отмена", role: .cancel) { selected = nil; quote = nil }
            }
        }
    }
}
struct NFTReceiptCard: View {
    let nft: Collectible
    let own: Bool
    let person: String
    let created: Int
    @State private var showDetails = false
    static func color(_ rgb: Int?, fallback: Int) -> Color {
        let v = rgb ?? fallback
        return Color(red: Double((v >> 16) & 255) / 255, green: Double((v >> 8) & 255) / 255, blue: Double(v & 255) / 255)
    }
    var body: some View {
        VStack(spacing: 8) {
            ZStack {
                if let asset = nft.symbol.asset {
                    GiftArt(asset: asset).frame(width: 48, height: 48).opacity(0.35).frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topTrailing)
                }
                if let asset = nft.model.asset { GiftArt(asset: asset).frame(width: 116, height: 116) }
            }.frame(height: 126)
            Text(own ? "Вы передали подарок" : "Вам передали подарок").font(.subheadline.bold())
            Text("\(nft.title) #\(nft.num)").font(.headline)
            Text(person).font(.caption)
            VStack(alignment: .leading, spacing: 5) {
                HStack { Text("Модель"); Spacer(); Text(nft.model.name).bold() }
                HStack { Text("Фон"); Spacer(); Text(nft.backdrop.name).bold() }
                HStack { Text("Узор"); Spacer(); Text(nft.symbol.name).bold() }
            }.font(.caption)
            Button { showDetails = true } label: {
                Text("Посмотреть подарок").font(.subheadline.bold()).frame(maxWidth: .infinity).padding(10).background(.white.opacity(0.18), in: Capsule())
            }.buttonStyle(.plain)
            Text(Date(timeIntervalSince1970: Double(created)), style: .time).font(.caption2).frame(maxWidth: .infinity, alignment: .trailing)
        }.padding(14).foregroundStyle(.white).frame(maxWidth: 270)
            .background(LinearGradient(colors: [Self.color(nft.backdrop.center, fallback: 0x7458a4), Self.color(nft.backdrop.edge, fallback: 0x39265d)], startPoint: .topLeading, endPoint: .bottomTrailing), in: RoundedRectangle(cornerRadius: 22))
            .frame(maxWidth: .infinity)
            .sheet(isPresented: $showDetails) { NFTDetailsScreen(snapshot: nft) }
    }
}
struct NFTDetailsScreen: View {
    @EnvironmentObject var session: Session
    @Environment(\.dismiss) var dismiss
    let snapshot: Collectible
    @State private var current: UniqueGiftDetails?
    @State private var error = ""
    var nft: Collectible { current?.collectible ?? snapshot }
    func attribute(_ title: String, _ model: GiftModel) -> some View {
        HStack {
            Text(title); Spacer(); Text(model.name)
            if let rarity = model.permille { Text(String(format: "%.1f%%", Double(rarity) / 10)).foregroundStyle(.secondary) }
        }
    }
    var body: some View {
        NavigationStack {
            List {
                Section {
                    if let asset = nft.model.asset { GiftArt(asset: asset).frame(height: 180).frame(maxWidth: .infinity) }
                    Text("\(nft.title) #\(nft.num)").font(.headline)
                    if let current { Text("Владелец: \(current.owner?.name ?? "Скрыт")") }
                    if !error.isEmpty { Text(error).font(.caption).foregroundStyle(.secondary) }
                }
                Section("Характеристики") {
                    attribute("Модель", nft.model)
                    attribute("Фон", nft.backdrop)
                    attribute("Узор", nft.symbol)
                }
            }.navigationTitle("Коллекционный подарок").navigationBarTitleDisplayMode(.inline)
                .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Закрыть") { dismiss() } } }
                .task {
                    guard let slug = snapshot.slug else { return }
                    do { current = try await session.api.get("/v1/gifts/unique/\(API.segment(slug))") }
                    catch { self.error = "Не удалось обновить сведения о владельце" }
                }
        }
    }
}
struct NFTTransferScreen: View {
    @EnvironmentObject var session: Session
    @Environment(\.dismiss) var dismiss
    let gift: Gift
    @State private var recipient = ""
    @State private var processing = false
    @State private var confirmation = false
    @State private var error = ""
    @State private var requestID = UUID().uuidString
    var target: String { recipient.trimmingCharacters(in: .whitespacesAndNewlines) }
    func transfer() async {
        guard !processing, !target.isEmpty, let version = gift.transfer_version else { return }
        processing = true; defer { processing = false }
        do {
            let result: TransferResult = try await session.api.post("/v1/gifts/\(gift.id)/transfer", ["recipient": target, "expected_version": version, "request_id": requestID])
            if result.ok { dismiss() } else { error = "Передача не подтверждена сервером" }
        } catch { self.error = error.localizedDescription }
    }
    var body: some View {
        NavigationStack {
            Form {
                if let nft = gift.collectible {
                    Section {
                        if let asset = nft.model.asset { GiftArt(asset: asset).frame(height: 140).frame(maxWidth: .infinity) }
                        Text("\(nft.title) #\(nft.num)").bold()
                    }
                }
                Section("Получатель") {
                    TextField("Номер пользователя Toxicgram", text: $recipient).textInputAutocapitalization(.never).autocorrectionDisabled().disabled(processing)
                        .onChange(of: recipient) { _, _ in requestID = UUID().uuidString }
                }
                if !error.isEmpty { Text(error).foregroundStyle(.red) }
                Button("Передать навсегда") { confirmation = true }.disabled(processing || target.isEmpty || target == session.profile?.number)
                if processing { ProgressView() }
            }.navigationTitle("Передача NFT").navigationBarTitleDisplayMode(.inline)
                .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Отмена") { dismiss() }.disabled(processing) } }
                .interactiveDismissDisabled(processing)
                .confirmationDialog("Передать подарок пользователю \(target)?", isPresented: $confirmation, titleVisibility: .visible) {
                    Button("Подтвердить передачу", role: .destructive) { Task { await transfer() } }
                    Button("Отмена", role: .cancel) {}
                } message: { Text("Владелец изменится. Отменить передачу нельзя.") }
        }
    }
}
struct SettingsScreen: View {
    @EnvironmentObject var session: Session
    @State private var money: Money?
    @State private var error = ""
    var body: some View {
        NavigationStack {
            List {
                if let p = session.profile {
                    Section {
                        HStack { Avatar(name: p.name); VStack(alignment: .leading, spacing: 4) { Text(p.name).font(.title2.bold()); Text(p.phone).foregroundStyle(.secondary); if let u = p.username, !u.isEmpty { Text("@\(u)").foregroundStyle(.blue) } } }
                        if p.collectible_number == true { Label("Коллекционный номер", systemImage: "diamond") }
                        if p.collectible_username == true { Label("Коллекционное имя", systemImage: "at") }
                        if p.premium == true { Label("Toxic Premium", systemImage: "star.circle.fill") }
                        if let bio = p.bio, !bio.isEmpty { Text(bio) }
                    }
                }
                if let money { Section("Баланс") { Label("\(money.stars) Toxic Stars", systemImage: "star.fill"); Label(String(format: "%.3f Gram", Double(money.gram_milli)/1000), systemImage: "diamond.fill") } }
                if !error.isEmpty { Text(error).foregroundStyle(.red) }
                if !session.error.isEmpty { Text(session.error).foregroundStyle(.red) }
                Section { Button("Выйти", role: .destructive) { Task { await session.logout() } } }
                Section("О приложении") { Text("Toxicgram iOS · 0.2.0 (Telegram-iOS 12.10 base)"); Text("Нативный клиент разработки").foregroundStyle(.secondary) }
            }.navigationTitle("Настройки").task {
                do { money = try await session.api.get("/v1/money"); error = "" } catch { self.error = error.localizedDescription }
            }
        }
    }
}


    struct OriginalButton: UIViewRepresentable {
        let title: String; let enabled: Bool; let action: () -> Void
        final class Host: UIView {
            let button = SolidRoundedButtonView(theme: SolidRoundedButtonTheme(backgroundColor: UIColor(red: 0.10, green: 0.52, blue: 0.91, alpha: 1), foregroundColor: .white), height: 50, cornerRadius: 16)
            override init(frame: CGRect) { super.init(frame: frame); addSubview(button) }
            required init?(coder: NSCoder) { fatalError("init(coder:)") }
            override func layoutSubviews() { super.layoutSubviews(); button.frame = bounds; _ = button.updateLayout(width: bounds.width, transition: .immediate) }
        }
        func makeUIView(context: Context) -> Host { Host(frame: .zero) }
        func updateUIView(_ uiView: Host, context: Context) {
            uiView.button.title = title; uiView.button.isEnabled = enabled; uiView.button.pressed = action
            uiView.setNeedsLayout()
        }
    }

    struct GiftArt: View {
        let asset: String
        @State private var path: String?
        @State private var failed = false
        var body: some View {
            Group {
                if let path { OriginalSticker(path: path) }
                else if failed { Image(systemName: "gift").foregroundStyle(.secondary) }
                else { ProgressView() }
            }.task(id: asset) {
                path = nil; failed = false
                do { let p = try await GiftCache.path(asset); if !Task.isCancelled { path = p } }
                catch { if !Task.isCancelled { failed = true } }
            }
        }
    }
    enum GiftCache {
        static func path(_ asset: String) async throws -> String {
            guard asset.range(of: "^[a-f0-9]{64}$", options: .regularExpression) != nil else { throw APIError(status: 0, detail: "Invalid asset") }
            let folder = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("ToxicgramGiftArt", isDirectory: true)
            try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
            let file = folder.appendingPathComponent(asset + ".tgs")
            if let data = try? Data(contentsOf: file), valid(data, asset) { return file.path }
            guard let url = URL(string: API.base + "/v1/gift-art/" + asset) else { throw APIError(status: 0, detail: "Invalid artwork URL") }
            let (data, response) = try await URLSession.shared.data(from: url)
            guard (response as? HTTPURLResponse)?.statusCode == 200, valid(data, asset) else { throw APIError(status: 0, detail: "Artwork verification failed") }
            try data.write(to: file, options: .atomic)
            return file.path
        }
        private static func valid(_ data: Data, _ asset: String) -> Bool {
            !data.isEmpty && data.count <= 262144 && SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined() == asset
        }
    }
    struct OriginalSticker: UIViewRepresentable {
        let path: String
        final class Host: UIView {
            let sticker = DefaultAnimatedStickerNodeImpl()
            var source: String?
            override init(frame: CGRect) {
                super.init(frame: frame)
                sticker.automaticallyLoadFirstFrame = true
                addSubview(sticker.view)
            }
            required init?(coder: NSCoder) { fatalError("init(coder:)") }
            override func layoutSubviews() { super.layoutSubviews(); sticker.frame = bounds; sticker.updateLayout(size: bounds.size) }
            override func didMoveToWindow() { super.didMoveToWindow(); sticker.visibility = window != nil }
            func configure(_ path: String) {
                guard source != path else { return }
                source = path
                sticker.setup(source: AnimatedStickerNodeLocalFileSource(name: path), width: 256, height: 256, playbackMode: .loop, mode: .direct(cachePathPrefix: nil))
                sticker.visibility = window != nil
            }
        }
        func makeUIView(context: Context) -> Host { Host(frame: .zero) }
        func updateUIView(_ uiView: Host, context: Context) { uiView.configure(path) }
        static func dismantleUIView(_ uiView: Host, coordinator: ()) { uiView.sticker.visibility = false; uiView.sticker.stop() }
    }

}
