// Standalone client for scripts/install.sh. The combined build has its own
// native entry point and links the same SkyfallApp library.
import SkyfallApp

MainActor.assumeIsolated { PlannerLauncher.run() }
