"""Create a visibly historical 30-second sample; does not publish."""
import json
from pathlib import Path
from fetch_news import original_graphic_fields
from explainer.integrated import run

ROOT = Path(__file__).resolve().parents[1]

def main():
    story=json.loads((ROOT/"explainer/demo_news.json").read_text(encoding="utf-8"))["news"][0]
    story.update(original_graphic_fields())
    story["category"]="ऐतिहासिक विज्ञान"
    story["headline"]="चंद्रयान-3 के तीन मुख्य उद्देश्य"
    story["detail"]="इसरो ने चंद्रयान तीन के तीन लक्ष्य रखे थे। चांद की सतह पर सुरक्षित तरीके से उतरना, रोवर चलाना और वैज्ञानिक प्रयोग करना। रोवर को वहां की मिट्टी और चट्टानों की रासायनिक बनावट का अध्ययन करने के लिए बनाया गया था।"
    story["source_url"]="https://www.isro.gov.in/ISRO_EN/Chandrayaan3_Details.html"
    path=ROOT/"output"/"demo_30_input.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({"news":[story]},ensure_ascii=False),encoding="utf-8")
    run(path,ROOT/"output"/"explainer_30_demo")

if __name__=="__main__":
    main()
