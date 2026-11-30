import numpy as np
from scipy import stats
import time
from datetime import datetime, timedelta

class TrendEngine:
    def __init__(self):
        pass

    def calculate_trend_metrics(self, data_points):
        """
        Calculate trend metrics for a time series.
        :param data_points: List of dicts with 'timestamp' and 'value'.
                            Example: [{'timestamp': 1678886400, 'value': 0.5}, ...]
        :return: Dict with trend analysis results.
        """
        if not data_points or len(data_points) < 2:
            return {
                "trend": "insufficient_data",
                "slope": 0,
                "z_score": 0,
                "is_significant": False,
                "anomalies": [],
                "thresholds": [],
                "smoothed_values": [],
                "timestamps": [],
                "original_values": []
            }

        # Sort by timestamp
        data_points.sort(key=lambda x: x['timestamp'])
        
        timestamps = np.array([d['timestamp'] for d in data_points])
        values = np.array([d['value'] for d in data_points])

        # 1. Theil-Sen Estimator for robust slope estimation
        slope, intercept, lo_slope, hi_slope = stats.theilslopes(values, timestamps, 0.95)
        
        # 2. Mann-Kendall Test for trend significance (Simplified implementation)
        # For small n (< 10), look up table. For large n, normal approximation.
        n = len(values)
        s = 0
        for i in range(n - 1):
            for j in range(i + 1, n):
                s += np.sign(values[j] - values[i])
        
        # Variance of S
        if n > 2:
            var_s = (n * (n - 1) * (2 * n + 5)) / 18
            if s > 0:
                z = (s - 1) / np.sqrt(var_s)
            elif s < 0:
                z = (s + 1) / np.sqrt(var_s)
            else:
                z = 0
        else:
            z = 0
            
        # Significance level alpha = 0.05, critical value ~1.96
        is_significant = abs(z) > 1.96
        
        trend_desc = "stable"
        if is_significant:
            if s > 0:
                trend_desc = "increasing"
            else:
                trend_desc = "decreasing"

        # 3. Dynamic Threshold & Anomaly Detection (Moving Average + STD)
        window_size = min(5, len(values) // 5 + 1) # Adaptive window
        smoothed_values = np.convolve(values, np.ones(window_size)/window_size, mode='valid')
        
        # Pad smoothed values to match original length for alignment
        pad_width = len(values) - len(smoothed_values)
        smoothed_values = np.pad(smoothed_values, (pad_width, 0), mode='edge')
        
        # Calculate dynamic threshold (Mean + 2 * STD of recent window)
        thresholds = []
        anomalies = []
        
        # Use a rolling window for threshold calculation
        rolling_window = max(10, len(values) // 4) if len(values) > 0 else 10
        
        for i in range(len(values)):
            start_idx = max(0, i - rolling_window)
            window_data = values[start_idx:i+1]
            
            if len(window_data) < 2:
                mean = values[i]
                std = 0
            else:
                mean = np.mean(window_data)
                std = np.std(window_data)
            
            # Dynamic threshold: Mean + 2 * STD (95% confidence interval)
            # If value > threshold, it's a potential anomaly/spike
            threshold = mean + 2 * std if std > 0 else mean * 1.5
            thresholds.append(threshold)
            
            if values[i] > threshold and i > 5: # Skip first few points to stabilize
                anomalies.append({
                    "index": i,
                    "timestamp": timestamps[i],
                    "value": values[i],
                    "threshold": threshold
                })

        return {
            "trend": trend_desc,
            "slope": slope,
            "z_score": z,
            "is_significant": is_significant,
            "anomalies": anomalies,
            "thresholds": thresholds, # Corresponding to each data point
            "smoothed_values": smoothed_values.tolist(),
            "timestamps": timestamps.tolist(),
            "original_values": values.tolist()
        }

    def aggregate_data(self, records, interval_minutes=60):
        """
        Aggregate raw records into time buckets.
        :param records: List of dicts from DB.
        :param interval_minutes: Size of each bucket.
        :return: List of aggregated data points.
        """
        if not records:
            return []
            
        # Sort records by timestamp
        records.sort(key=lambda x: x.get('created_at', 0))
        
        if not records:
            return []
            
        start_ts = records[0].get('created_at', 0)
        end_ts = records[-1].get('created_at', 0)
        
        if start_ts == 0:
            return []

        interval_seconds = max(1, interval_minutes * 60)
        buckets = {}
        
        # Create buckets
        if interval_seconds > 0:
            current_ts = (start_ts // interval_seconds) * interval_seconds
            end_bucket_ts = (end_ts // interval_seconds) * interval_seconds
        else:
            # Fallback if interval is somehow 0
            current_ts = start_ts
            end_bucket_ts = end_ts
            interval_seconds = 1
            
        # Prevent infinite loops if timestamps are messed up
        if end_bucket_ts < current_ts:
            end_bucket_ts = current_ts
            
        # Limit the number of buckets to prevent memory issues
        if (end_bucket_ts - current_ts) / interval_seconds > 10000:
            interval_seconds = max(3600, (end_bucket_ts - current_ts) // 1000)
            current_ts = (start_ts // interval_seconds) * interval_seconds
            end_bucket_ts = (end_ts // interval_seconds) * interval_seconds
            
        while current_ts <= end_bucket_ts:
            buckets[current_ts] = []
            current_ts += interval_seconds
            
        # Fill buckets
        for r in records:
            ts = r.get('created_at', 0)
            if ts == 0: continue
            
            if interval_seconds > 0:
                bucket_key = (ts // interval_seconds) * interval_seconds
            else:
                bucket_key = ts
                
            # If timestamp is out of range of our buckets (due to floating point or other issues), snap to nearest
            if bucket_key < start_ts: bucket_key = (start_ts // interval_seconds) * interval_seconds
            if bucket_key > end_bucket_ts: bucket_key = end_bucket_ts
            
            # Use risk_score if available, otherwise confidence if prediction is '网暴', else 0
            val = r.get('risk_score')
            if val is None:
                # Fallback logic
                if r.get('prediction') == '网暴':
                    val = r.get('confidence', 0.5) * 100 # Normalize to 0-100 scale
                else:
                    val = r.get('confidence', 0) * 10 # Low risk
            else:
                # Ensure risk score is on a reasonable scale (0-100)
                # Assuming existing risk_score might be small (0-1), multiply by 100 if needed
                # Based on previous code, CRI seems to be around 0-1 range or higher depending on PR.
                # Let's assume it needs to be normalized or used as is.
                # If CRI > 100, clip it? Or just use it.
                # Let's normalize to 0-100 for consistent frontend display if it's small.
                if val < 2.0: # Heuristic check
                    val *= 100
            
            if bucket_key not in buckets:
                buckets[bucket_key] = [] # Should be created above, but safe guard
            buckets[bucket_key].append(val)
            
        # Calculate stats per bucket
        aggregated = []
        sorted_keys = sorted(buckets.keys())
        for k in sorted_keys:
            vals = buckets[k]
            if vals:
                avg_val = np.mean(vals)
                max_val = np.max(vals)
                count = len(vals)
            else:
                avg_val = 0
                max_val = 0
                count = 0
            
            aggregated.append({
                "timestamp": k,
                "value": avg_val,
                "max_value": max_val,
                "count": count
            })
            
        return aggregated
