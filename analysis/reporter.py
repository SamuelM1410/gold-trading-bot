#!/usr/bin/env python3
"""
ANALYSIS MODULE
===============
Performance analysis and visualization.

Features:
- Equity curve charts
- Trade distribution analysis
- Performance metrics visualization
- Strategy comparison charts

Usage:
    from analysis import Analyzer
    
    analyzer = Analyzer()
    analyzer.plot_equity_curve(results)
    analyzer.print_report(results)
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Optional
from datetime import datetime, timedelta
import os

try:
    import config.settings as config
except Exception:
    config = None

# For visualization (optional)
try:
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    import plotly.express as px
    PLOTLY_AVAILABLE = True
except ImportError:
    print("📦 Installing plotly for visualization...")
    import subprocess
    subprocess.run(['pip', 'install', 'plotly', '-q'])
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots
    PLOTLY_AVAILABLE = True


class Analyzer:
    """Performance analysis and reporting"""
    
    def __init__(self, output_dir: Optional[str] = None):
        if output_dir is None:
            output_dir = str(config.ANALYSIS_DIR) if config else "analysis"
        self.output_dir = str(output_dir)
        os.makedirs(self.output_dir, exist_ok=True)
        print("📊 Analyzer initialized")
    
    def plot_equity_curve(
        self, 
        equity_data, 
        title: str = "Equity Curve",
        save_path: Optional[str] = None
    ):
        """Plot equity curve from backtest results"""
        if not PLOTLY_AVAILABLE:
            print("❌ Plotly not available")
            return
        
        # Convert to DataFrame if needed
        if hasattr(equity_data, 'equity_curve'):
            df = equity_data.equity_curve
        else:
            df = equity_data
        
        fig = go.Figure()
        
        # Equity line
        fig.add_trace(go.Scatter(
            x=df.index,
            y=df['Equity'],
            mode='lines',
            name='Equity',
            line=dict(color='#00D4AA', width=2)
        ))
        
        # Add drawdown indicator
        running_max = df['Equity'].cummax()
        drawdown = (df['Equity'] - running_max) / running_max * 100
        
        fig.add_trace(go.Scatter(
            x=df.index,
            y=drawdown,
            mode='lines',
            name='Drawdown %',
            line=dict(color='#FF6B6B', width=1),
            yaxis='y2'
        ))
        
        fig.update_layout(
            title=title,
            xaxis_title='Date',
            yaxis_title='Equity ($)',
            yaxis2=dict(
                title='Drawdown %',
                overlaying='y',
                side='right',
                showgrid=False
            ),
            template='plotly_dark',
            hovermode='x unified'
        )
        
        if save_path:
            fig.write_html(save_path)
            print(f"📊 Chart saved to {save_path}")
        else:
            fig.show()
    
    def plot_trades_distribution(self, trades: List, save_path: Optional[str] = None):
        """Plot distribution of winning/losing trades"""
        if not PLOTLY_AVAILABLE:
            print("❌ Plotly not available")
            return
        
        pnl_values = [t.pnl_pips for t in trades]
        
        fig = go.Figure()
        
        # Histogram
        colors = ['#00D4AA' if p > 0 else '#FF6B6B' for p in pnl_values]
        
        fig.add_trace(go.Histogram(
            x=pnl_values,
            nbinsx=30,
            marker_color=colors,
            name='Trades'
        ))
        
        fig.update_layout(
            title='Trade PnL Distribution',
            xaxis_title='Pips',
            yaxis_title='Count',
            template='plotly_dark'
        )
        
        if save_path:
            fig.write_html(save_path)
            print(f"📊 Chart saved to {save_path}")
        else:
            fig.show()
    
    def plot_monthly_returns(self, equity_df: pd.DataFrame, save_path: Optional[str] = None):
        """Plot monthly returns heatmap"""
        if not PLOTLY_AVAILABLE:
            print("❌ Plotly not available")
            return
        
        # Resample to monthly returns
        equity_df['Returns'] = equity_df['Equity'].pct_change()
        monthly_returns = equity_df['Returns'].resample('M').sum() * 100
        
        # Create month/year grid
        monthly_df = monthly_returns.to_frame('Return')
        monthly_df['Month'] = monthly_df.index.month
        monthly_df['Year'] = monthly_df.index.year
        
        # Pivot for heatmap
        pivot = monthly_df.pivot_table(values='Return', index='Month', columns='Year')
        
        fig = go.Figure(data=go.Heatmap(
            z=pivot.values,
            x=[str(y) for y in pivot.columns],
            y=['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 
               'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][:len(pivot)],
            colorscale='RdYlGn',
            text=np.round(pivot.values, 1),
            texttemplate='%{text}%',
            textfont={"size": 10},
            hoverongaps=False
        ))
        
        fig.update_layout(
            title='Monthly Returns Heatmap (%)',
            template='plotly_dark'
        )
        
        if save_path:
            fig.write_html(save_path)
            print(f"📊 Chart saved to {save_path}")
        else:
            fig.show()
    
    def plot_comparison(self, results_list: List, save_path: Optional[str] = None):
        """Plot comparison of multiple strategy results"""
        if not PLOTLY_AVAILABLE:
            print("❌ Plotly not available")
            return
        
        strategies = []
        win_rates = []
        profits = []
        sharpes = []
        
        for result in results_list:
            if hasattr(result, 'strategy_id'):
                strategies.append(result.strategy_id)
                win_rates.append(result.win_rate)
                profits.append(result.total_pnl_percent)
                sharpes.append(result.sharpe_ratio)
        
        fig = make_subplots(
            rows=1, cols=3,
            subplot_titles=['Win Rate (%)', 'Profit (%)', 'Sharpe Ratio']
        )
        
        # Win Rate
        fig.add_trace(go.Bar(
            x=strategies,
            y=win_rates,
            marker_color='#00D4AA',
            name='Win Rate'
        ), row=1, col=1)
        
        # Profit
        colors = ['#00D4AA' if p > 0 else '#FF6B6B' for p in profits]
        fig.add_trace(go.Bar(
            x=strategies,
            y=profits,
            marker_color=colors,
            name='Profit'
        ), row=1, col=2)
        
        # Sharpe
        fig.add_trace(go.Bar(
            x=strategies,
            y=sharpes,
            marker_color='#4ECDC4',
            name='Sharpe'
        ), row=1, col=3)
        
        fig.update_layout(
            title='Strategy Comparison',
            showlegend=False,
            template='plotly_dark'
        )
        
        if save_path:
            fig.write_html(save_path)
            print(f"📊 Chart saved to {save_path}")
        else:
            fig.show()
    
    def print_report(self, results, title: str = "BACKTEST REPORT"):
        """Print a detailed backtest report"""
        print("\n" + "=" * 60)
        print(f"📊 {title}")
        print("=" * 60)
        
        print("\n🎯 STRATEGY INFO")
        print("-" * 40)
        print(f"Strategy ID: {results.strategy_id}")
        
        print("\n📈 TRADE STATISTICS")
        print("-" * 40)
        print(f"Total Trades: {results.total_trades}")
        print(f"Winning Trades: {results.winning_trades}")
        print(f"Losing Trades: {results.losing_trades}")
        print(f"Win Rate: {results.win_rate:.2f}%")
        
        print("\n💰 PROFIT/LOSS")
        print("-" * 40)
        print(f"Total PnL: {results.total_pnl_pips:.2f} pips")
        print(f"Return: {results.total_pnl_percent:.2f}%")
        print(f"Average Win: {results.avg_win_pips:.2f} pips")
        print(f"Average Loss: {results.avg_loss_pips:.2f} pips")
        print(f"Largest Win: {results.largest_win_pips:.2f} pips")
        print(f"Largest Loss: {results.largest_loss_pips:.2f} pips")
        
        print("\n📉 RISK METRICS")
        print("-" * 40)
        print(f"Max Drawdown: ${results.max_drawdown_pips:.2f} ({results.max_drawdown_percent:.2f}%)")
        print(f"Profit Factor: {results.profit_factor:.2f}")
        print(f"Sharpe Ratio: {results.sharpe_ratio:.2f}")
        print(f"Expectancy: {results.expectancy:.2f} pips/trade")
        
        print("\n📅 ACTIVITY")
        print("-" * 40)
        print(f"Avg Trades/Day: {results.avg_trades_per_day:.2f}")
        
        print("\n" + "=" * 60)
    
    def generate_summary(self, results_list: List) -> pd.DataFrame:
        """Generate summary table of all backtests"""
        data = []
        
        for result in results_list:
            data.append({
                'Strategy': result.strategy_id,
                'Trades': result.total_trades,
                'Win Rate %': round(result.win_rate, 1),
                'Total PnL (pips)': round(result.total_pnl_pips, 1),
                'Return %': round(result.total_pnl_percent, 2),
                'Profit Factor': round(result.profit_factor, 2),
                'Max DD %': round(result.max_drawdown_percent, 2),
                'Sharpe': round(result.sharpe_ratio, 2),
            })
        
        df = pd.DataFrame(data)
        df = df.sort_values('Return %', ascending=False)
        
        return df
    
    def export_trades_to_csv(self, trades: List, filename: str = "trades_export.csv"):
        """Export trades to CSV file"""
        data = []
        
        for trade in trades:
            data.append({
                'Entry Date': trade.entry_date,
                'Exit Date': trade.exit_date,
                'Direction': trade.direction,
                'Entry Price': trade.entry_price,
                'Exit Price': trade.exit_price,
                'PnL (pips)': trade.pnl_pips,
                'PnL %': trade.pnl_percent,
                'Entry Reason': trade.entry_reason,
                'Exit Reason': trade.exit_reason,
            })
        
        df = pd.DataFrame(data)
        filepath = os.path.join(self.output_dir, filename)
        df.to_csv(filepath, index=False)
        
        print(f"📁 Trades exported to {filepath}")
        return df


def demo():
    """Demonstrate analysis functionality"""
    print("=" * 60)
    print("📊 ANALYSIS MODULE - Demo")
    print("=" * 60)
    
    analyzer = Analyzer()
    
    print("\n📊 Analysis features available:")
    print("   - Equity curve plotting")
    print("   - Trade distribution analysis")
    print("   - Monthly returns heatmap")
    print("   - Strategy comparison")
    print("   - Export to CSV")
    
    print("\n✅ Analysis module ready!")
    print("   Run backtests first to generate data for analysis!")


if __name__ == "__main__":
    demo()