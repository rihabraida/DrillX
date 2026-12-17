"""Train once: python3 -m Diagraphie.scripts.train_model /path/reference.xlsx"""
import argparse
from pathlib import Path

from Diagraphie.drillx import model_store
from Diagraphie.server import DATA_DIR,ROOT


def main():
    parser=argparse.ArgumentParser(description='Train the reusable lithology/P2O5 predictor; training rows stay out of target exports.')
    parser.add_argument('workbook',nargs='?',type=Path,default=ROOT/'source/examples/F1_UP_paired_gamma_P2O5_synthetic.csv')
    parser.add_argument('--data-dir',type=Path,default=DATA_DIR,help='Saved acquisition folder (the platform uses database/diagraphie)')
    args=parser.parse_args()
    model=model_store.train(args.data_dir/'.models',args.workbook.read_bytes(),args.workbook.name)
    print(f"Saved model {model['id']} · {model['training_record_count']} reference samples · {model['origin']}")


if __name__=='__main__':main()
