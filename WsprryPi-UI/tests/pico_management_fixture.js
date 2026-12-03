// SPDX-License-Identifier: MIT
'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs'), vm = require('node:vm'), path = require('node:path');
const source = fs.readFileSync(path.join(__dirname, '../data/pico-management.js'), 'utf8');
const config = {enabled:false,station:{callsign:'AA0NT',locator:'EM18',power_dbm:20},
  wifi:{ssid:'test-network',password:null,ntp_ipv4:'192.0.2.1'},schedules:[{period_s:120,phase_s:0}],
  allow_unqualified_frequency:true,allow_non_amateur_frequency:true};
const target = {scope:'member',device_id:'a'.repeat(32),boot_id:'1'.repeat(32)};
function browser(exchange, producer = source) {
  const fields = new Map(), requests = [], networkReads = [];
  const element = id => {
    if (!fields.has(id)) fields.set(id, {value:'',checked:false,disabled:false,hidden:false,textContent:'',listeners:{},
      replaceChildren(...children){this.options=children;this.value=children[0]?.value || "";},dataset:{picoResource:['pico-member-callsign','pico-member-locator','pico-member-power'].includes(id)?'station':'hardware'}, setAttribute(){},addEventListener(name,callback){this.listeners[name]=callback;}});
    return fields.get(id);
  };
  class Option {constructor(text,value){this.textContent=text;this.value=value;}}
  const root = {Option,confirm:()=>true,document:{readyState:'complete',getElementById:element,querySelectorAll:selector=>selector==='[data-pico-resource]' ? [...fields.entries()].filter(([id])=>/^pico-member-(callsign|locator|power|rf|button|amplifier|amplifier-polarity|indicator|indicator-gp|polarity)$/.test(id)).map(([,e])=>e) : []},
    DeviceCatalogUi:{read:()=>({Transport:'network'})}, crypto:require("node:crypto").webcrypto, AbortSignal, AbortController,setTimeout,clearTimeout,
    fetch:async (url, options) => {
      const request = {url,...options,body:options.body ? JSON.parse(options.body) : null};
      if (url.endsWith('/network') && (!options.method || options.method === 'GET')) {
        networkReads.push(request);
        return response({enabled:true,requested_enabled:null,withdrawal_pending:false});
      }
      if (!(url.endsWith('/member/management') && (!options.method || options.method === 'GET'))) requests.push(request);
      if (url.endsWith('/member/management') && (!options.method || options.method === 'GET'))
        return response(root.managementState || {carrier:'engineering_mtls',host:'',connected:false,selection_id:'f'.repeat(32),session:null});
      return exchange(request);
    }};
  root.window=root; vm.runInNewContext(producer,root);
  root.PicoManagement.setAvailability(true);
  return {root,fields,requests,networkReads,element,click:async id=>{ await new Promise(resolve=>setImmediate(resolve)); return element(id).listeners.click(); }};
}
const response = (body, status=200, etag='"r1"') => ({ok:status===200,status,headers:{get:()=>etag},json:async()=>({...body,contract:"Wsprry-Control/1"})});
const context = (c=config) => ({schema:'pico-settings',target,config:structuredClone(c),update_strategy:'merge',reboot_required:false});
module.exports = {browser, response, context, config, target};
