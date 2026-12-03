import Link from "next/link";

export default function PrivacyPolicyPage() {
  return (
    <div className="min-h-screen bg-terminal-bg text-terminal-text p-6 md:p-12">
      <div className="max-w-3xl mx-auto bg-terminal-panel border border-terminal-border rounded-xl p-8 space-y-6">
        <div className="flex items-center justify-between border-b border-terminal-border pb-4">
          <div>
            <h1 className="text-xl font-bold text-white">ApexPaper — Privacy Policy &amp; Disclaimer</h1>
            <p className="text-xs text-terminal-muted mt-1">Effective Date: December 2026</p>
          </div>
          <Link
            href="/"
            className="px-3 py-1.5 rounded-md bg-terminal-accent text-white text-xs font-semibold"
          >
            Back to Terminal
          </Link>
        </div>

        <section className="space-y-2 text-sm leading-relaxed">
          <h2 className="text-base font-semibold text-white">1. Paper Trading Simulator Only</h2>
          <p className="text-terminal-muted">
            ApexPaper is strictly a virtual paper-trading simulator for educational and strategy-testing
            purposes. It does not execute real-money trades, accept real deposits, connect to live
            brokerage accounts, or provide financial/investment advice.
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed">
          <h2 className="text-base font-semibold text-white">2. Data We Collect</h2>
          <p className="text-terminal-muted">
            When you create an account, we store your email address, username, encrypted password hash
            (bcrypt), and your virtual paper-trading records (virtual balances, simulated orders,
            positions, trade history, and journal notes).
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed">
          <h2 className="text-base font-semibold text-white">3. Account &amp; Data Deletion</h2>
          <p className="text-terminal-muted">
            You can permanently delete your account and all associated simulated trading data at any
            time directly inside the app via <strong>Portfolio → Delete Account</strong>.
          </p>
        </section>

        <section className="space-y-2 text-sm leading-relaxed">
          <h2 className="text-base font-semibold text-white">4. Market Data Attribution</h2>
          <p className="text-terminal-muted">
            Market prices are sourced from public feeds and may be live, delayed, or derived depending
            on the asset class as labeled on each instrument.
          </p>
        </section>
      </div>
    </div>
  );
}
