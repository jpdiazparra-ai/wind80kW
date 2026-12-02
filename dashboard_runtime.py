"""Load the current Block 4 source after a Streamlit application update."""
import hashlib
import importlib
from pathlib import Path
import sys
from threading import RLock

APP_RELEASE = '2026.11.17.1'
_MODULES = ('display_currency', 'timeline_scroll', 'timeline_export', 'calendar_html', 'capital_risk', 'capital_risk_methods', 'capital_risk_state', 'capital_risk_view', 'capital_risk_methods_view', 'capital_risk_summary', 'capital_calendar_source', 'capital_calendar_view', 'capital_explorer', 'capital_charts', 'capital_detail', 'commercial_report', 'commercial_excel', 'commercial_comparison', 'commercial_analysis', 'valuation_data', 'valuation_finance', 'lcoe_finance', 'monte_carlo_lcoe', 'valuation_lcoe', 'valuation_interactive', 'valuation_costs', 'valuation_report', 'valuation_view', 'projection_matrix', 'monte_carlo_view', 'valuation80_data', 'valuation80_project', 'valuation80_unit', 'valuation80_lcoe', 'valuation80_report', 'market_analytics', 'market_pdf', 'market_study', 'valuation80_view', 'valuation10_data', 'valuation10_costs', 'valuation10_project', 'valuation10_unit', 'valuation10_lcoe', 'valuation10_report', 'valuation10_view', 'simulation_v2', 'simulation_integration', 'analysis_option')
_ROOT = Path(__file__).resolve().parent
_reload_lock = RLock()
_loaded_revision = None
_renderer = None


def dashboard_revision():
    digest = hashlib.sha256()
    for name in _MODULES:
        digest.update(name.encode('utf-8'))
        source = _ROOT / f'{name}.py'
        if not source.exists():
            source = _ROOT / name / '__init__.py'
        digest.update(source.read_bytes())
    return digest.hexdigest()


def render_analysis_option(refresh_nonce, render_navigation):
    global _loaded_revision, _renderer
    revision = dashboard_revision()
    with _reload_lock:
        if revision != _loaded_revision:
            # Reload dependencies first: rerunning app.py alone can retain their
            # previous functions in Python's module cache on a running server.
            importlib.invalidate_caches()
            for name in _MODULES:
                module = importlib.reload(sys.modules[name]) if name in sys.modules else importlib.import_module(name)
            _renderer = module.render_analysis_option
            _loaded_revision = revision
        renderer = _renderer
    return renderer(refresh_nonce, render_navigation)
