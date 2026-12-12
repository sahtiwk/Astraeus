import os
import sys
import json
import tempfile
import time

# Add project root to sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from src.parser import parse_log_text
from src.anomaly import detect_anomalies
from src.vector_store import VectorStore

def validate_fixture(raw_text, ground_truth):
    """Map physical lines to injected incidents, refusing stale label files."""
    from tests.generate_mock_data import ANOMALY_SCENARIOS

    scenarios = {s['type']: s['messages'] for s in ANOMALY_SCENARIOS}
    lines = raw_text.splitlines()
    owners = {}
    previous = 0
    for index, entry in enumerate(ground_truth):
        start, end = entry['start_line'], entry['end_line']
        if not (previous < start <= end <= len(lines)
                and lines[start-1][:19] == entry['start_ts']
                and lines[end-1][:19] == entry['end_ts']
                and [line[20:] for line in lines[start-1:end]] == scenarios.get(entry['type'])):
            raise ValueError(f'Stale benchmark fixture at incident {index+1}. Regenerate both files.')
        owners.update(dict.fromkeys(range(start, end+1), index))
        previous = end
    if any(i not in owners and line[20:].startswith(('[ERROR]', '[FATAL]'))
           for i, line in enumerate(lines, 1)):
        raise ValueError('Missing benchmark labels. Regenerate both files.')
    return owners


def run_retrieval_benchmark(log_file: str, truth_file: str):
    print("--- Synthetic retrieval diagnostic (not held-out generalization accuracy) ---")
    
    if not os.path.exists(log_file) or not os.path.exists(truth_file):
        print("Error: Missing mock data files. Run generate_mock_data.py first.")
        return None
        
    with open(log_file, 'r', encoding='utf-8') as f:
        raw_text = f.read()
        
    with open(truth_file, 'r', encoding='utf-8') as f:
        ground_truth = json.load(f)
        
    owners = validate_fixture(raw_text, ground_truth)
    print("Parsing logs and detecting anomalies...")
    events = parse_log_text(raw_text)
    anomalies = detect_anomalies(events)
    print(f"Detected {len(anomalies)} anomalies to index.")
    
    # Create a temporary VectorStore
    temp_dir = tempfile.mkdtemp()
    test_db_path = os.path.join(temp_dir, "chromadb_test")
    vs = VectorStore(db_path=test_db_path)
    
    # One detector group can cover multiple injections. Exclude every
    # incident sharing any of their source lines from the retrieval score.
    anomaly_types = {}
    incident_groups = {}
    for anomaly in anomalies:
        groups = {owners[start] for start, _ in anomaly.evidence_ranges if start in owners}
        types = {ground_truth[i]['type'] for i in groups}
        incident_groups[anomaly.chunk_id] = groups
        anomaly_types[anomaly.chunk_id] = next(iter(types)) if len(types) == 1 else 'unknown'

    print(f"Mapped anomalies to {len(set(anomaly_types.values()))} ground truth types.")

    print("Indexing anomalies into local Vector Store...")
    start_time = time.time()
    index_result = vs.index_anomaly_chunks(anomalies)
    if index_result.failed:
        raise RuntimeError(f"Indexing failed for {len(index_result.failed)} chunks; benchmark invalid")
    index_time = time.time() - start_time
    print(f"Indexing completed in {index_time:.2f} seconds.")
    


    # Calculate Top-3 Accuracy
    print("Evaluating Top-3 Accuracy...")
    correct_top3 = 0
    total_queries = 0
    
    for anomaly in anomalies:
        query_type = anomaly_types.get(anomaly.chunk_id, "unknown")
        if query_type == "unknown":
            continue
            
        # We only evaluate if there is at least one other anomaly of the same type
        own = incident_groups[anomaly.chunk_id]
        if not any(v == query_type and own.isdisjoint(incident_groups[k])
                   for k, v in anomaly_types.items()):
            continue
            
        total_queries += 1
        
        try:
            # Query Top-4 since the query itself might be returned as Top 1
            excluded = [cid for cid, group in incident_groups.items() if group & own]
            results = vs.query_similar_anomalies(anomaly.chunk_text, limit=3, exclude_ids=excluded)
            
            # Remove the query anomaly itself
            filtered_results = [r for r in results if r.chunk_id != anomaly.chunk_id]
            top_3 = filtered_results[:3]
            
            # Check if any of the top-3 results share the same type
            hit = False
            for res in top_3:
                res_type = anomaly_types.get(res.chunk_id)
                if res_type == query_type:
                    hit = True
                    break
                    
            if hit:
                correct_top3 += 1
        except Exception as e:
            print(f"Query failed: {e}")
            
    accuracy = (correct_top3 / total_queries) * 100 if total_queries > 0 else 0
    print(f"\n--- Top-3 Retrieval Accuracy: {accuracy:.2f}% ({correct_top3}/{total_queries}) ---")
    
    return {
        "index_time": index_time,
        "total_queries": total_queries,
        "correct_top3": correct_top3,
        "top_3_accuracy": accuracy
    }

if __name__ == "__main__":
    test_dir = os.path.dirname(os.path.abspath(__file__))
    log_file = os.path.join(test_dir, "test_100k.log")
    truth_file = os.path.join(test_dir, "ground_truth.json")
    run_retrieval_benchmark(log_file, truth_file)
