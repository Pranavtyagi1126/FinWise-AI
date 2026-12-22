import { Link } from 'react-router-dom'
import { TrendingUp, Zap, Shield, Target, Calculator, GitBranch, Sparkles, LineChart, ListTree } from 'lucide-react'

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-navy-900">
      {/* Hero Section */}
      <div className="relative overflow-hidden">
        <div className="absolute inset-0 bg-gradient-to-br from-teal-500/10 via-transparent to-purple-500/10" />
        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 py-16 sm:py-24">
          <div className="text-center">
            <div className="flex justify-center items-center gap-2 mb-6">
              <div className="w-16 h-16 bg-gradient-to-br from-teal-400 to-teal-600 rounded-2xl flex items-center justify-center">
                <TrendingUp className="w-8 h-8 text-white" />
              </div>
            </div>
            <h1 className="text-5xl sm:text-6xl lg:text-7xl font-black text-white mb-6 leading-tight">
              FinWise <span className="text-transparent bg-clip-text bg-gradient-to-r from-teal-400 to-teal-600">AI</span>
            </h1>
            <p className="text-xl sm:text-2xl text-white/70 mb-8 max-w-2xl mx-auto">
              An AI-Powered Financial Decision Intelligence & Digital Twin Platform
            </p>
            <p className="text-base sm:text-lg text-white/50 mb-10 max-w-xl mx-auto">
              FinWise AI does not merely tell you what you spent. It simulates what may happen to your
              financial future when you make different decisions — then explains the risks and helps you
              choose a better strategy.
            </p>
            <div className="flex flex-col sm:flex-row items-center justify-center gap-4">
              <Link to="/register" className="btn-primary w-full sm:w-auto">
                Get Started Free
              </Link>
              <Link to="/login" className="btn-secondary w-full sm:w-auto">
                Sign In
              </Link>
            </div>
          </div>
        </div>
      </div>

      {/* Features */}
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-16">
        <h2 className="text-3xl sm:text-4xl font-bold text-white text-center mb-12">Why FinWise AI?</h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
          <FeatureCard
            icon={GitBranch}
            title="Financial Digital Twin"
            description="Simulate income shocks, new EMIs, emergencies and purchases against your real finances before committing."
          />
          <FeatureCard
            icon={Calculator}
            title="Purchase Decision Intelligence"
            description="Compare upfront, EMI, delayed and lower-cost alternatives with computed affordability and risk."
          />
          <FeatureCard
            icon={Shield}
            title="Explainable Risk Engine"
            description="A 0–100 Financial Health Score plus threshold-based risk indicators that state exactly why they fired."
          />
          <FeatureCard
            icon={Sparkles}
            title="Context-Aware AI Copilot"
            description="Groq-powered guidance over your validated numbers — with a deterministic offline engine as fallback."
          />
          <FeatureCard
            icon={LineChart}
            title="Predictive Analytics"
            description="Moving-average and trend-based forecasts for expenses, cash flow and savings, with honest accuracy labels."
          />
          <FeatureCard
            icon={ListTree}
            title="Transaction Intelligence"
            description="CSV import with duplicate detection, categorisation, anomaly and recurring-payment detection."
          />
        </div>
      </div>

      {/* How It Works */}
      <div className="max-w-5xl mx-auto px-4 sm:px-6 py-16">
        <h2 className="text-3xl sm:text-4xl font-bold text-white text-center mb-12">How It Works</h2>
        <div className="space-y-6">
          <StepCard step="1" title="Set up your profile" desc="Enter income, expenses, commitments and savings goals." />
          <StepCard step="2" title="Import transactions" desc="Upload a statement CSV — duplicates, categories, anomalies and recurring payments are detected." />
          <StepCard step="3" title="Simulate decisions" desc="Run the Purchase Simulator and the Financial Digital Twin to compare futures." />
          <StepCard step="4" title="Understand your risk" desc="Read the explainable health score, risk indicators and personalised recommendations." />
          <StepCard step="5" title="Ask the AI Copilot" desc="Get guidance grounded in your validated numbers, then record your decision." />
        </div>
      </div>

      {/* CTA */}
      <div className="max-w-4xl mx-auto px-4 sm:px-6 py-16 text-center">
        <div className="card p-10 bg-gradient-to-br from-teal-500/20 via-navy-700 to-purple-500/20">
          <h2 className="text-3xl sm:text-4xl font-bold text-white mb-4">Ready to take control?</h2>
          <p className="text-white/60 mb-8 text-lg">Start making smarter financial decisions today.</p>
          <Link to="/register" className="btn-primary inline-block">
            Create Your Free Account
          </Link>
        </div>
      </div>

      {/* Footer */}
      <footer className="border-t border-white/10 py-8">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 text-center text-white/40 text-sm">
          <p>© 2026 FinWise AI | Team Synapse | KIET University</p>
          <p className="mt-2">For educational purposes. Not professional financial advice.</p>
        </div>
      </footer>
    </div>
  )
}

function FeatureCard({ icon: Icon, title, description }) {
  return (
    <div className="card p-6 hover:scale-[1.02] transition-transform duration-200">
      <div className="w-12 h-12 rounded-xl bg-teal-500/20 flex items-center justify-center mb-4">
        <Icon className="w-6 h-6 text-teal-400" />
      </div>
      <h3 className="text-lg font-semibold text-white mb-2">{title}</h3>
      <p className="text-white/60 text-sm">{description}</p>
    </div>
  )
}

function StepCard({ step, title, desc }) {
  return (
    <div className="flex items-start gap-4 card p-5">
      <div className="w-10 h-10 rounded-full bg-gradient-to-br from-teal-400 to-teal-600 flex items-center justify-center flex-shrink-0 font-bold text-white">
        {step}
      </div>
      <div className="flex-1">
        <h4 className="font-semibold text-white mb-1">{title}</h4>
        <p className="text-sm text-white/60">{desc}</p>
      </div>
    </div>
  )
}
