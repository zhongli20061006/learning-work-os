import {createRoot} from "react-dom/client";
import {DocxReader} from "../src/materials/DocxReader";
const body={document:{reader_structure_version:1,blocks:[
  {block_id:1,kind:"heading",heading_level:1,text:"文档标题"},
  {block_id:2,kind:"paragraph",text:"第一段真实正文"},
  {block_id:3,kind:"table",rows:[["首格文字","第二格文字"]]},
]}};
createRoot(document.getElementById("root")!).render(<DocxReader materialId="fixture" sourceSha={"a".repeat(64)} parseResultId="frozen-result" body={body}
  onSelect={selection=>{document.getElementById("result")!.textContent=JSON.stringify(selection.inputs || [selection.input]);}} />);
const output=document.createElement("pre");output.id="result";document.body.append(output);
