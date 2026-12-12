from huggingface_hub import snapshot_download
for split in ("test", "train"):
    snapshot_download(
        repo_id="csaybar/CloudSEN12-high",
        repo_type="dataset",
        local_dir="/home/ale/vffe-cloud",
        allow_patterns=[f"{split}/L1C_B2.dat", f"{split}/L1C_B3.dat",
                        f"{split}/L1C_B4.dat", f"{split}/LABEL_manual_hq.dat",
                        f"{split}/metadata.csv"],
    )
    print("terminado", split, flush=True)
