const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict');
const nodes={}, element=()=>({value:'',style:{},children:[],append(child){this.children.push(child)},get firstChild(){return this.children[0]},setAttribute(){},click(){this.onclick?.()},replaceChildren(){this.children=[]},focus(){}});
const document={getElementById:id=>nodes[id]??=element(),createElement:element};
let exported;
const ctx=vm.createContext({document,Blob,URL:{createObjectURL(blob){exported=blob;return 'blob:test'}},setTimeout(){}});
vm.runInContext(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0],ctx);
assert.equal(nodes.samples.children.length,4);
for(const button of nodes.samples.children){
 button.click();assert(nodes.flags.children.length>0);
 nodes.after.click();assert.equal(nodes.message.textContent,'Open the app to view your update.');
 nodes.before.click();assert.equal(nodes.message.textContent,nodes.body.value);
}
nodes.clear.click();assert(nodes.card.hidden);
nodes.body.value='person@example.invalid';nodes.body.oninput();
assert.match(nodes.flags.firstChild.textContent,/Contact details/);
nodes.save.click();
exported.text().then(text=>{assert.deepEqual(JSON.parse(text),{title:'New update',body:'Open the app to view your update.'});console.log('Samples, preview toggles, clear, contact detection and export passed')});
