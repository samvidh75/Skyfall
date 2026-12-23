import AppKit
import SkyfallCore

/// Sets a slider to a number and a menu to one of its options directly, where
/// a drag or a click on an opened menu would only guess. The control is read
/// again afterwards: what it says then is the result.
enum ControlValue {
    static let sliders: Set<String> = ["AXSlider", "AXIncrementor"]
    static let menus: Set<String> = ["AXPopUpButton"]

    static func number(_ text: String) -> Double? {
        Double(text.trimmingCharacters(in: CharacterSet(charactersIn: " %").union(.whitespaces)).replacingOccurrences(of: ",", with: "."))
    }

    static func same(_ a: String, _ b: String) -> Bool {
        func plain(_ s: String) -> String { s.split(whereSeparator: \.isWhitespace).joined(separator: " ").lowercased() }
        return !plain(b).isEmpty && plain(a) == plain(b)
    }

    /// The number the slider shows once it is where it was asked to be, else
    /// nil. `clickAt` clicks at a share of its length: near the number at
    /// once, then single steps. A page reports a new value a moment later, so
    /// each step waits for it.
    static func slide(_ node: AXNode, to wanted: Double, clickAt: (Double) -> Bool = { _ in false }) -> Double? {
        func now() -> Double? { CoveredPage.refresh(node.pid); return node.attr(kAXValueAttribute).flatMap { ($0 as? NSNumber)?.doubleValue } ?? node.value.flatMap(Double.init) }
        let low = (node.attr(kAXMinValueAttribute) as? NSNumber)?.doubleValue, high = (node.attr(kAXMaxValueAttribute) as? NSNumber)?.doubleValue
        var target = wanted
        if let low, let high, low < high {
            // "80%" of a slider that runs from 0 to 1.
            if high <= 1, wanted > 1, wanted <= 100 { target = low + (high - low) * wanted / 100 }
            target = min(max(target, low), high)
        }
        let span = (high ?? 100) - (low ?? 0)
        let close = max(span / 1000, 0.0001)  // 79 is not 80
        if node.set(kAXValueAttribute, target as CFNumber) {
            for _ in 0..<8 {
                usleep(25_000)
                if let v = now(), abs(v - target) <= close { return v }
            }
        }
        guard var at = now() else { return nil }
        func change(within: Double) -> Double {
            let end = Date().addingTimeInterval(within)
            while Date() < end {
                usleep(10_000)
                if let v = now(), v != at { return v }
            }
            return at
        }
        if let low, let high, low < high, abs(at - target) > span * 0.03, clickAt((target - low) / (high - low)) { at = change(within: 0.5) }
        let end = Date().addingTimeInterval(4)
        var last = Double.infinity
        while abs(at - target) > close, Date() < end {
            let up = at < target
            // The size of a step is known: all but the last ones at once, as
            // each reading of a page behind another window takes a moment.
            if last.isFinite, last > 0, case let steps = Int(abs(at - target) / last) - 1, steps >= 3 {
                for _ in 0..<min(steps, 200) { guard node.perform(up ? kAXIncrementAction : kAXDecrementAction) else { break } }
                let from = at
                at = change(within: 0.8)
                for _ in 0..<12 {  // until the page has taken them all
                    usleep(40_000)
                    guard let v = now(), v != at else { break }
                    at = v
                }
                if at == from { break }
                last = .infinity
                continue
            }
            guard node.perform(up ? kAXIncrementAction : kAXDecrementAction) else { break }
            let next = change(within: 0.4)
            if next == at { break }
            last = abs(next - at)
            if abs(next - target) >= abs(at - target) {  // the step is larger than what is left: back to the nearer one
                let nearer = abs(next - target) > abs(at - target)
                at = next
                if nearer, node.perform(up ? kAXDecrementAction : kAXIncrementAction) { at = change(within: 0.4) }
                break
            }
            at = next
        }
        return abs(at - target) <= max(close, last.isFinite ? last : 0) ? at : nil
    }

    /// True once the menu shows `option`. The letters of the option select it
    /// in a menu that has the keyboard, without opening it. They are typed
    /// only when the menu really has it (`focused`): a page behind another
    /// window says yes to the request and leaves the keyboard in a text field.
    /// Otherwise the menu is opened: once the keyboard is in its list
    /// (`listOpen`), the letters pick the option and Return takes it.
    /// `behind`: the window lies behind the user's. Opening the menu there
    /// brings the whole browser above their window, so it is never opened:
    /// the page gives the menu the keyboard, `behind` makes its window the
    /// app's own active one, and the letters pick the option. (Method of Cua
    /// Driver, MIT, see Native/Resources/Notices/Cua-and-yabai.txt.)
    static func choose(_ node: AXNode, _ option: String, behind: (() -> Bool)? = nil, focused: () -> Bool, listOpen: () -> Bool, type: () -> Bool,
                       press: (String) -> Void) -> Bool {
        func shows() -> Bool {
            for _ in 0..<16 {
                CoveredPage.refresh(node.pid)
                if same(node.value ?? "", option) || same(node.title, option) { return true }
                usleep(30_000)
            }
            return false
        }
        func soon(_ check: () -> Bool) -> Bool {
            for _ in 0..<20 {
                if check() { return true }
                usleep(25_000)
            }
            return false
        }
        if same(node.value ?? "", option) { return true }
        if let behind {
            guard node.set(kAXFocusedAttribute, kCFBooleanTrue),
                  soon({ CoveredPage.refresh(node.pid); return node.attr(kAXFocusedAttribute) as? Bool == true }),
                  behind(), type() else { return false }
            return shows() || shows()
        }
        if node.set(kAXValueAttribute, option as CFString), shows() { return true }
        if !listOpen(), node.set(kAXFocusedAttribute, kCFBooleanTrue), focused(), type(), shows() { return true }
        if !listOpen() {
            guard node.perform(kAXPressAction), soon(listOpen) else { return false }
        }
        usleep(80_000)
        guard type() else { return false }
        usleep(120_000)
        press("return")
        return shows()
    }
}
