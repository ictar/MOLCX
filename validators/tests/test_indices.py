import pytest
import warnings
import numpy as np
import pandas as pd
from indices import calculate_comprehensive_metrics

# =========================================================
# Test Cases for Comprehensive Metrics Calculation `calculate_comprehensive_metrics`
# =========================================================
def test_perfect_classification(tmp_path):
    """Scenario: 3 classes, all predictions correct."""
    y_true = np.array([1, 2, 3])
    y_pred = np.array([1, 2, 3])
    labels = [1, 2, 3]
    names = ['A', 'B', 'C']

    cm, metrics = calculate_comprehensive_metrics(y_true, y_pred, labels, names, tmp_path)

    assert metrics['Overall_Accuracy'] == 1.0
    assert metrics['Kappa'] == 1.0
    assert metrics['mIoU'] == 1.0
    assert metrics['Pontius_Quantity_Disagreement'] == 0.0
    assert metrics['Pontius_Allocation_Disagreement'] == 0.0
    
    # verify classification report generated
    assert (tmp_path / "confusion_matrix.csv").exists()

def test_manual_calculation_logic(tmp_path):
    """
    Core mathematical validation: Manually construct data and compare results step by step.
    
    Scenario:
    - Class 1 (Water): 3 True samples. Prediction: 2 Correct, 1 Wrong (misclassified as Land).
    - Class 2 (Land):  2 True samples. Prediction: 1 Correct, 1 Wrong (misclassified as Water).
    
    Arrays:
    y_true = [1, 1, 1, 2, 2]
    y_pred = [1, 1, 2, 2, 1]
    
    Confusion Matrix:
             Pred 1   Pred 2   Total(Support)
    True 1     2        1        3
    True 2     1        1        2
    Total      3        2        5
    """
    y_true = np.array([1, 1, 1, 2, 2])
    y_pred = np.array([1, 1, 2, 2, 1])
    labels = [1, 2]
    names = ['Water', 'Land']

    cm, metrics = calculate_comprehensive_metrics(y_true, y_pred, labels, names, tmp_path)
    
    # Begin to verufy each metric based on the confusion matrix and definitions:
    # Read class report
    report_df = pd.read_csv(tmp_path / "classification_report.csv", index_col=0)
    # Read IoU report
    iou_df = pd.read_csv(tmp_path / "class_iou.csv", index_col="Class")

    # 1. Verify Confusion Matrix
    expected_cm = np.array([[2, 1], [1, 1]])
    np.testing.assert_array_equal(cm, expected_cm)

    # 2. Verify Overall Accuracy, Kappa and Balanced Accuracy
    # (2+1)/5 = 0.6
    assert metrics['Overall_Accuracy'] == pytest.approx(0.6)
    # P_o = 0.6
    # P_e = (3/5 * 3/5) + (2/5 * 2/5) = 0.36 + 0.16 = 0.52
    # Kappa = (0.6 - 0.52) / (1 - 0.52) = 0.08 / 0.48 = 1/6 ≈ 0.166666
    assert metrics['Kappa'] == pytest.approx(0.1666666, abs=1e-5)
    # PA_Water = 2/3, PA_Land = 1/2
    # Balanced Acc = (2/3 + 1/2) / 2 = (4/6 + 3/6)/2 = 7/12 ≈ 0.583333
    assert metrics['Balanced_Accuracy'] == pytest.approx(0.5833333, abs=1e-5)
    
    # 3. Verify MCC (Matthews Correlation Coefficient)
    # MCC = (TP*TN - FP*FN) / sqrt((TP+FP)(TP+FN)(TN+FP)(TN+FN))
    # In binary classification, TP=2, TN=1, FP=1, FN=1 (take Water for positive class)
    # MCC = (2*1 - 1*1) / sqrt(3*3*2*2) = 1 / 6 ≈ 0.166666
    assert metrics['MCC'] == pytest.approx(0.1666666, abs=1e-5)
    
    # 4. Verify Precision, Recall, F1 for each class (from classification report)
    # Class Water (True=1)
    # TP=2, FN=1 (Pred as Land), FP=1 (Land Pred as Water)
    # Support = 3
    # PA (Recall) = TP / (TP+FN) = 2/3
    # UA (Precision) = TP / (TP+FP) = 2/3
    # F1 = 2 * (2/3 * 2/3) / (4/3) = 2/3  
    assert report_df.loc['Water', 'PA'] == pytest.approx(0.666666, abs=1e-5)
    assert report_df.loc['Water', 'UA'] == pytest.approx(0.666666, abs=1e-5)
    assert report_df.loc['Water', 'F1'] == pytest.approx(0.666666, abs=1e-5)
    assert report_df.loc['Water', 'Support'] == 3
    # Class Land (True=2)
    # TP=1, FN=1, FP=1
    # Support = 2
    # PA (Recall) = TP / (TP+FN) = 1/2 = 0.5
    # UA (Precision) = TP / (TP+FP) = 1/2 = 0.5
    # F1 = 0.5
    assert report_df.loc['Land', 'PA'] == pytest.approx(0.5)
    assert report_df.loc['Land', 'UA'] == pytest.approx(0.5)
    assert report_df.loc['Land', 'F1'] == pytest.approx(0.5)
    assert report_df.loc['Land', 'Support'] == 2

    # 4. Verify mIoU and Per-class IoU
    # IoU_Water = 2 / (2+1+1) = 0.5
    # IoU_Land  = 1 / (1+1+1) = 0.333333
    # mIoU = (0.5 + 0.333333) / 2 = 0.416666
    assert metrics['mIoU'] == pytest.approx(0.4166666, abs=1e-5)
    # IoU = TP / (TP + FP + FN)
    # Water: 2 / (2 + 1 + 1) = 2/4 = 0.5
    assert iou_df.loc['Water', 'IoU'] == pytest.approx(0.5)
    # Land: 1 / (1 + 1 + 1) = 1/3 ≈ 0.333333
    assert iou_df.loc['Land', 'IoU'] == pytest.approx(0.333333, abs=1e-5)

    # 5. Verify Pontius Disagreement
    # True Prop (Rows sums / 5): [3/5, 2/5] = [0.6, 0.4]
    # Pred Prop (Col sums / 5):  [3/5, 2/5] = [0.6, 0.4]
    # Quantity Disagreement: |0.6 - 0.6| + |0.4 - 0.4| = 0
    # Total Disagreement: 1 - 0.6 = 0.4
    # Allocation Disagreement: 0.4 - 0 = 0.4
    assert metrics['Pontius_Quantity_Disagreement'] == pytest.approx(0.0)
    assert metrics['Pontius_Allocation_Disagreement'] == pytest.approx(0.4)

def test_missing_metrics_edge_case(tmp_path):
    """Verify that when a class is completely misclassified, the metrics for that class are 0 and no division by zero errors occur."""
    # The ground truth has only class 1, but the prediction has only class 2. This means:
    # For class 1: TP=0, FN=2, FP=0 -> PA=0, UA=0 (safe division), F1=0, IoU=0
    # For class 2: TP=0, FN=0, FP=2 -> PA=0 (safe), UA=0, F1=0, IoU=0
    y_true = np.array([1, 1])
    y_pred = np.array([2, 2])
    labels = [1, 2]
    names = ['A', 'B']
    
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="y_pred contains classes not in y_true")
        _, metrics = calculate_comprehensive_metrics(y_true, y_pred, labels, names, tmp_path)
    report_df = pd.read_csv(tmp_path / "classification_report.csv", index_col=0)
    iou_df = pd.read_csv(tmp_path / "class_iou.csv", index_col="Class")
    
    # Class A:
    # TP=0, FN=2, FP=0 -> Recall(PA)=0, Precision(UA)=0/0=0(safe), IoU=0
    assert report_df.loc['A', 'PA'] == 0.0
    assert report_df.loc['A', 'UA'] == 0.0
    assert report_df.loc['A', 'F1'] == 0.0
    assert iou_df.loc['A', 'IoU'] == 0.0
    
    # Balanced Acc = (PA_A + PA_B)/2 = (0 + 0)/2 = 0 
    # Note: Class B has Support of 0, sklearn's balanced_accuracy will handle it by ignoring that class in the average.
    # In sklearn's balanced_accuracy, if y_true has only class A and no class B, it will only compute the Recall for class A.
    # Here y_true has only [1, 1], which means only class A exists
    # PA_A = 0/2 = 0.
    # Balanced Acc should be 0.
    assert metrics['Balanced_Accuracy'] == 0.0
    
def test_pontius_quantity_error(tmp_path):
    """Verify Pontius Quantity Disagreement when there is a complete mismatch in class distribution between true and predicted labels."""
    # The ground truth has only class 1, but the prediction has only class 2.
    y_true = np.array([1, 1, 1])
    y_pred = np.array([2, 2, 2])
    labels = [1, 2]
    names = ['A', 'B']

    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="y_pred contains classes not in y_true")
        _, metrics = calculate_comprehensive_metrics(y_true, y_pred, labels, names, tmp_path)

    # OA = 0
    # True Dist: A=1.0, B=0.0
    # Pred Dist: A=0.0, B=1.0
    # Quantity Error = (|1-0| + |0-1|)/2 = 1.0
    assert metrics['Overall_Accuracy'] == 0.0
    assert metrics['Pontius_Quantity_Disagreement'] == pytest.approx(1.0)
    # Because there is no correct spatial overlap and the total disagreement is fully accounted for by quantity disagreement, allocation disagreement should be 0.
    assert metrics['Pontius_Allocation_Disagreement'] == pytest.approx(0.0)

def test_missing_labels_handling(tmp_path):
    """Verify handling of missing classes in the data (zero division protection)"""
    # The label 3 is defined but not present in y_true or y_pred. This should not cause errors, and the metrics for class 3 should be 0.
    y_true = np.array([1, 2, 1])
    y_pred = np.array([1, 2, 2])
    labels = [1, 2, 3] # 3 is missing
    names = ['A', 'B', 'C']

    cm, metrics = calculate_comprehensive_metrics(y_true, y_pred, labels, names, tmp_path)

    # It should run without errors, and the metrics for class 3 should be 0 or handled gracefully.
    assert cm.shape == (3, 3) # The confusion matrix should still be 3x3, with the last row and column corresponding to class 3 being all zeros.
    
    # Check that the report file exists and contains the expected classes and metrics, especially for the missing class (Class C).
    report_file = tmp_path / "classification_report.csv"
    assert report_file.exists()
    
    df = pd.read_csv(report_file, index_col=0)
    assert 'C' in df.index
    assert df.loc['C', 'F1'] == 0.0

def test_unknown_label_exception(tmp_path):
    """Verify that an exception is raised when y_true contains labels that are not defined in the labels list."""
    y_true = np.array([1, 99]) # 99 is unknown
    y_pred = np.array([1, 1])
    labels = [1, 2]
    names = ['A', 'B']

    # Use pytest.raises to catch the exception and verify the error message contains "Unknown labels"
    with pytest.raises(Exception) as excinfo:
        calculate_comprehensive_metrics(y_true, y_pred, labels, names, tmp_path)
    
    assert "Unknown labels" in str(excinfo.value)

def test_pa_ua_renaming_check(tmp_path):
    """
    Verify that the classification report uses PA and UA instead of Recall and Precision.
    Recall -> PA
    Precision -> UA
    """
    y_true = np.array([1, 2])
    y_pred = np.array([1, 2])
    labels = [1, 2]
    names = ['A', 'B']
    
    calculate_comprehensive_metrics(y_true, y_pred, labels, names, tmp_path)
    
    df = pd.read_csv(tmp_path / "classification_report.csv")
    cols = df.columns.tolist()
    
    assert "PA" in cols, "Recall should be renamed to PA"
    assert "UA" in cols, "Precision should be renamed to UA"
    assert "F1" in cols
    assert "Support" in cols
    
    # verify not existing
    assert "recall" not in cols
    assert "precision" not in cols

def test_metrics_from_confusion_matrix_matches_sklearn():
    import numpy as np
    from sklearn.metrics import (accuracy_score, balanced_accuracy_score, cohen_kappa_score, confusion_matrix,
                                 matthews_corrcoef)
    from indices import metrics_from_confusion_matrix
    rng = np.random.default_rng(1)
    labels = [1, 2, 3, 4, 5]
    for _ in range(20):
        y_true = rng.choice(labels, 3000, p=[0.6, 0.2, 0.1, 0.1, 0.0])  # class 5 never in y_true
        y_pred = np.where(rng.random(3000) < 0.8, y_true, rng.choice(labels, 3000))
        cm = confusion_matrix(y_true, y_pred, labels=labels)
        m = metrics_from_confusion_matrix(cm)
        assert np.isclose(m['Overall_Accuracy'], accuracy_score(y_true, y_pred))
        assert np.isclose(m['Kappa'], cohen_kappa_score(y_true, y_pred))
        assert np.isclose(m['MCC'], matthews_corrcoef(y_true, y_pred))
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            assert np.isclose(m['Balanced_Accuracy'], balanced_accuracy_score(y_true, y_pred))
        assert np.isclose(m['Pontius_Quantity_Disagreement'] + m['Pontius_Allocation_Disagreement'],
                          1 - m['Overall_Accuracy'])
    assert np.isnan(metrics_from_confusion_matrix(np.zeros((3, 3)))['Kappa'])
