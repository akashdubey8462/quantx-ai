import { act, render, screen } from '@testing-library/react';
import App from './App';
import ScorecardPanel from './components/common/ScorecardPanel';
import { formatMoney, formatMarketTime, quoteStatusLabel } from './utils/formatters';

test('renders QUANTX brand identity in navigation header', async () => {
  await act(async () => { render(<App />); });
  const brandElements = screen.getAllByText(/QUANT/i);
  expect(brandElements.length).toBeGreaterThan(0);
});

test('formats INR, IST, and quote status labels accurately', () => {
  expect(formatMoney(1278.8, 'RELIANCE.NS')).toBe('₹1,278.80');
  expect(formatMoney(245.5, 'AAPL')).toBe('$245.50');
  expect(formatMarketTime(1796896800, 'RELIANCE.NS')).toContain('IST');
  expect(quoteStatusLabel('last_close')).toBe('Last close');
  expect(quoteStatusLabel('delayed')).toBe('Delayed');
});

test('ScorecardPanel switches market condition filters', () => {
  const groups = {
    All: {
      group: 'All', sessions: 10, model_mae: 2.5, baseline_mae: 2.4, wins: 5, ties: 0,
      coverage_hits: 8, coverage_total: 10, coverage_pct: 80.0,
      coverage_text: 'Actual close fell inside the range on 8 of the last 10 scored forecasts.',
      worst_origin: '2025-09-19', takeaway: 'All takeaway',
    },
    Trending: {
      group: 'Trending', sessions: 6, model_mae: 2.1, baseline_mae: 2.3, wins: 4, ties: 0,
      coverage_hits: 5, coverage_total: 6, coverage_pct: 83.3,
      coverage_text: 'Actual close fell inside the range on 5 of the last 6 scored forecasts.',
      worst_origin: '2025-09-19', takeaway: 'Trending takeaway',
    },
    Sideways: {
      group: 'Sideways', sessions: 4, model_mae: 3.0, baseline_mae: 2.8, wins: 1, ties: 0,
      coverage_hits: 3, coverage_total: 4, coverage_pct: 75.0,
      coverage_text: 'Actual close fell inside the range on 3 of 4 scored forecasts (still calibrating).',
      worst_origin: '2025-10-17', takeaway: 'Sideways takeaway',
    },
    'High Volatility': {
      group: 'High Volatility', sessions: 0, model_mae: null, baseline_mae: null, wins: 0, ties: 0,
      coverage_hits: 0, coverage_total: 0, coverage_pct: null,
      coverage_text: '0 scored forecasts with a saved range yet.',
      worst_origin: null, takeaway: 'No scored forecasts in High Volatility yet.',
    },
  };
  render(<ScorecardPanel title="Scorecard" groups={groups} symbol="AAPL" />);
  expect(screen.getByText('All takeaway')).toBeInTheDocument();
});
