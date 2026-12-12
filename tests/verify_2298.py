import os
import sys
import json

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from tests.generate_mock_data import generate_mock_logs
from tests.benchmark_retrieval import run_retrieval_benchmark

def main():
    test_dir = os.path.dirname(os.path.abspath(__file__))
    log_file = os.path.join(test_dir, "test_2300_incidents.log")
    truth_file = os.path.join(test_dir, "ground_truth_2300.json")

    # We need ~2300 incidents. If anomaly_frequency=100, then 230,000 logs gives 2300 incidents.
    print("Generating mock logs for ~2300 anomalies...")
    anomalies = generate_mock_logs(log_file, num_lines=230000, anomaly_frequency=100)
    
    with open(truth_file, 'w') as f:
        json.dump(anomalies, f, indent=2)
        
    print(f"Generated {len(anomalies)} anomalies. Ground truth saved.")

    print("Running retrieval benchmark...")
    results = run_retrieval_benchmark(log_file, truth_file)
    print("Verification complete.")

if __name__ == "__main__":
    main()
