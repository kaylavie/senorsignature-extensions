const fs=require('fs'), path=require('path');
const root=path.resolve(__dirname,'../..');
const ot=require(require.resolve('opentype.js',{paths:[root]}));
const input=path.join(root,'public/fonts/signatures');
const out=path.join(__dirname,'dialogs'); fs.mkdirSync(out,{recursive:true});
const files=fs.readdirSync(input).filter(f=>/\.ttf$/i.test(f)).sort();
if(!files.length) throw Error('No TTF fonts found in '+input);
const fonts=files.map(file=>{
 const buffer = fs.readFileSync(path.join(input, file));
 const arrayBuffer = buffer.buffer.slice(
     buffer.byteOffset,
     buffer.byteOffset + buffer.byteLength
 );
 const font = ot.parse(arrayBuffer);
 if (!font || typeof font.charToGlyph !== 'function') {
     throw new Error('Unable to parse font: ' + file);
 } const glyphs={};
 const codes=[...Array.from({length:559},(_,i)=>i+32),...Array.from({length:112},(_,i)=>i+0x2000)];
 for(const code of codes){ const ch=String.fromCodePoint(code),g=font.charToGlyph(ch); if(!g.index)continue;
 const p=g.getPath(0,0,100),b=p.getBoundingBox();
 glyphs[code]={id:g.index,d:p.commands.length?p.toPathData(4):'',box:[b.x1,b.y1,b.x2,b.y2],advance:g.advanceWidth*100/font.unitsPerEm}; }
 const kerning={}; for(const [k,v] of Object.entries(font.kerningPairs||{}))kerning[k]=v*100/font.unitsPerEm;
 const name=font.names.fontFamily?.en||file.replace(/\.ttf$/i,'');
 return {name,file,glyphs,kerning};
});
if(new Set(fonts.map(f=>f.name)).size!==fonts.length)throw Error('Duplicate font family names; keep one static TTF per family.');
fs.writeFileSync(path.join(out,'typed-fonts.json'),JSON.stringify(fonts));
const licenseDir=path.join(out,'font-licenses'); fs.mkdirSync(licenseDir,{recursive:true});
function copyLicenses(dir,relative=''){for(const e of fs.readdirSync(dir,{withFileTypes:true})){const src=path.join(dir,e.name),rel=path.join(relative,e.name);if(e.isDirectory())copyLicenses(src,rel);else if(/license|ofl|copyright|apache|notice/i.test(e.name)&&!/\.(ttf|otf|woff2?)$/i.test(e.name)){const dst=path.join(licenseDir,rel);fs.mkdirSync(path.dirname(dst),{recursive:true});fs.copyFileSync(src,dst);}}}
copyLicenses(input); console.log('Generated outlines for '+fonts.length+' fonts. Verify all font licenses before distribution.');
