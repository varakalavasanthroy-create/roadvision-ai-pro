# Run 10E public data evidence ledger

**No acquisitions approved.** Metadata and primary documents only. No candidate images or weights retrieved. HOLD requires further evidence, not merely conversion to COCO. Quarantine and IP-011 exclusions are not eligible. Counts come from publishers or file lists. The original project discovery records remain unchanged.

## Additional findings and source rechecks

- [RADROAD](https://www.kaggle.com/datasets/rohitsuresh15/radroad-anomaly-detection) lists MIT, 11,800 images and 371 scenarios. Its [paper](https://doi.org/10.1007/978-981-97-2004-0_34) is cited on the card. The card merges cars with motorbikes and potholes with other damage. No verified independent privacy, per-asset capture chain or vehicle/session mapping. HOLD.
- [Driver assistant data](https://www.kaggle.com/datasets/prabhusomsaitalari/dataset-for-driver-assistant-ml-models) describes hometown phone captures, LabelMe labels including animal, pedestrian, pothole and speed_beaker. Terms listed as Other. No verified commercial grant. HOLD.
- [Rural India dashcam](https://zenodo.org/records/15869374) lists CC BY 4.0. Original forward-facing frames with road boundary polygons, not the six object labels. Needs provenance groups, privacy evidence and annotation work. HOLD.
- [Indian footpath damage](https://zenodo.org/records/17154852) lists CC BY 4.0 for 583 footpath images. Sidewalk segmentation does not establish roadway pothole labels. Out of scope.
- [Vellore to Bangalore](https://www.kaggle.com/datasets/surya498/irapsd-v2b-v01) lists GPL 2, outside this path.
- [Speed Hump/Bump](https://api.datacite.org/dois/10.17632/xt5bjdhy5g.1) metadata confirms CC BY 4.0 and marked and unmarked humps. The abstract does not establish capture location or privacy clearance. HOLD.
- Rechecked the Kerala subset's LICENSE and the Kaggle cards for Mumbai, IIT Delhi and auto-rickshaws. The software-worded MIT license and dataset README need a documented scope review. None supplied a complete reviewed release.

Queries included Indian traffic vehicles, Indian pedestrian dataset, India stray cattle roads, pothole India, speed breaker India and Indian dashcam on Kaggle, Hugging Face, Zenodo and DataCite. Some queries returned no matches or timed out. This is a bounded search. No claim of absence across the platforms.

## Initial Kaggle, Hugging Face and GitHub review

| Source | Declared terms | Reported size | Decision | Evidence |
|---|---|---|---|---|
| [indian-road-dataset](https://huggingface.co/datasets/thirdeyelabs/indian-road-dataset) | CC BY 4.0 | 645714 frames, 8437 clips | IP-011 BLOCKED | Original card discloses YOLO11m and SegFormer-B5 fine-tuned on IDD. Machine labels, GPS. Format alone is not the reason for exclusion.  |
| [indian-road-dataset](https://huggingface.co/datasets/addu1209/indian-road-dataset) | CC BY 4.0 | 646014 frames claimed | QUARANTINE | ThirdEye attribution, divergent counts. No independent clean lineage. Do not use as a substitute.  |
| [indian-road-benchmark](https://huggingface.co/datasets/thirdeyelabs/indian-road-benchmark) | CC BY 4.0 | 450 dev, 454 test | HOLD | Independent human annotations per card. Held-back test boxes, crowd/ignore regions. No pothole or speed breaker. No D4 clearance. Preserve benchmark separation.  |
| [indian-road-dataset](https://www.kaggle.com/datasets/mansayy/indian-road-dataset) | MIT | 4000+ images and videos reported | HOLD | Atal Setu, Mumbai. Possible collection partner. Confirm rights, consent, redaction before storage, groups and cloud processing.  |
| [iit-delhi-campus-pedestrian-dataset-detection](https://www.kaggle.com/datasets/aryangarg01/iit-delhi-campus-pedestrian-dataset-detection) | CC0: Public Domain | 149 train, 30 validation | HOLD | IIT Delhi campus. VOC XML includes shadows. No independent D4 or split evidence.  |
| [Indian-Pedestrian-Intention-Dataset](https://github.com/Drupad-DeV/Indian-Pedestrian-Intention-Dataset) | MIT (subset) | 17 clips | HOLD | Trivandrum. README explicitly covers subset. No demonstrated D4 consent, edge redaction or cloud clearance. [Source](https://github.com/Drupad-DeV/Indian-Pedestrian-Intention-Dataset/blob/main/LICENSE) |
| [JATAYUv1.0-vehicle-detection-UAV-Dataset](https://github.com/Abhijnan-Maji/JATAYUv1.0-vehicle-detection-UAV-Dataset) | No verified dataset grant | nearly 30000 aerial images | HOLD | JATAYU. India, UAV viewpoint. Citation is not authorization.  |
| [auto-rickshaw-detection](https://www.kaggle.com/datasets/uzairahmad1434/auto-rickshaw-detection) | Apache 2.0 | unknown | HOLD | No verified India capture chain, original rights or fleet consent.  |
| [modes-dataset-of-stray-animals](https://www.kaggle.com/datasets/bsridevi/modes-dataset-of-stray-animals) | CC0: Public Domain | 400k composites per description | QUARANTINE | Foreground overlays, not real road captures. Source layers and rights not established.  |
| [indian-road-obstacle-detection-dataset](https://github.com/vsh9705/indian-road-obstacle-detection-dataset) | Custom text headed MIT | 827 train / 103 val / 104 test list lines | QUARANTINE | Publicly available photos curated by authors. No per-photo grant or D4 evidence. [Source](https://github.com/vsh9705/indian-road-obstacle-detection-dataset/blob/main/docs/dataset_collection.md) |
| [pothole-detection-dataset-annotated-yolov8](https://www.kaggle.com/datasets/varadpisale/pothole-detection-dataset-annotated-yolov8) | CC0: Public Domain | unknown | QUARANTINE | Uploader explicitly mixes self-captured and scraped photos.  |
| [pothole-dataset-indian-indian-road-dataset](https://www.kaggle.com/datasets/harshlokhande7/pothole-dataset-indian-indian-road-dataset) | Unknown | unknown | HOLD | No verified source rights or group history.  |
| [speed-breaker-rumbler-dataset](https://huggingface.co/datasets/Aditya2302/speed-breaker-rumbler-dataset) | CC BY 4.0 | Approx. 380 daytime / 240 rumble / 340 night | QUARANTINE | Composite with unspecified Roboflow upstream. Separate Mendeley DOI declares CC BY 4.0 but does not establish India, privacy or fleet clearance. Rumblers require a mapping decision. [Source](https://doi.org/10.17632/xt5bjdhy5g.1) |
| [inr-speed-bump](https://www.kaggle.com/datasets/akshaysahoo/inr-speed-bump) | Unknown | unknown | HOLD | INR speed bump classification. No verified grant for training or object boxes.  |
| [speed-breaker-detection](https://www.kaggle.com/datasets/vidishathool/speed-breaker-detection) | MIT | unknown | HOLD | Insufficient original source evidence.  |
| [speed-breaker1](https://www.kaggle.com/datasets/zapbot/speed-breaker1) | Apache 2.0 | unknown | HOLD | License tag alone. No verified India collection history.  |
| [pothole-and-speed-breaker-dataset](https://www.kaggle.com/datasets/sannyshankaranml/pothole-and-speed-breaker-dataset) | Unknown | unknown | HOLD | Original rights and India collection not established.  |
| [Indian-road-perception](https://github.com/KHALEEL-FUTURE/Indian-road-perception) | MIT project badge | unknown | IP-011 BLOCKED | README explicitly uses IDD and IDD-AW.  |
| [DashIndo3D](https://github.com/ananya12k/DashIndo3D) | GPL-3.0 project | unknown | IP-011 BLOCKED | README explicitly uses IDD-Multimodal.  |
