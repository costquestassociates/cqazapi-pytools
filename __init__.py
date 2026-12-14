import requests
from requests.adapters import HTTPAdapter
from urllib3 import Retry
import urllib.parse
import time
import queue
from concurrent.futures import ThreadPoolExecutor, as_completed
import math
import sqlite3
import json
import os
import hashlib
import csv
import copy
from collections import OrderedDict
from contextlib import closing
import random

csv.field_size_limit(100000000)

def flatten(nested, separator="_", root_keys_to_ignore=None):
    out = {}
    if root_keys_to_ignore is None:
        root_keys_to_ignore = set()

    def _flatten(obj, parent_key=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if parent_key == "" and k in root_keys_to_ignore:
                    continue
                new_key = f"{parent_key}{separator}{k}" if parent_key else str(k)
                _flatten(v, new_key)
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                new_key = f"{parent_key}{separator}{i}" if parent_key else str(i)
                _flatten(v, new_key)
        else:
            out[parent_key] = obj

    _flatten(nested)
    return out


class cqazapipytools:

    def __init__(self, apikey:str, baseurl:str = 'https://api.costquest.com/', cachepath:str = None, maxretries:int = 3, quietmode:bool = False, ignoreerrors:bool = False, conn_timeout:int = 10, read_timeout:int = 120):
        self.apikey = apikey
        self.baseurl = baseurl
        self.sessionpool = queue.Queue()
        self.count = 0
        self.total = 0
        self.cachepath = cachepath
        self.usecache = False
        self.maxretries = maxretries
        self.quietmode = quietmode
        if not cachepath == None:
            self.usecache = True
            self.createCache()
        self.conn_timeout = conn_timeout
        self.read_timeout = read_timeout
        self.ignoreerrors = ignoreerrors
        self.listapis = self.apiAction('accountcontrol/listapis', 'GET', usecache=False)
        self.failedrequests = []

    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_value, traceback):
       self.closeSessions()
    
    def closeSessions(self):
        while not self.sessionpool.empty():
            try:
                session = self.sessionpool.get_nowait()
                session.close()
            except queue.Empty:
                break
 
    def clearCache(self):
        if os.path.exists(self.cachepath):
            os.remove(self.cachepath)
        self.createCache()
    
    def createCache(self):
        with closing(sqlite3.connect(self.cachepath)) as cn:

            cn = sqlite3.connect(self.cachepath)
            cr = cn.cursor()
            cr.execute('create table if not exists cache (hashvalue text, response text);')
            cr.execute('create index if not exists hashvalue_index on cache (hashvalue);')
            cn.commit()
    
    def saveCache(self, url, method, data, response):
        with closing(sqlite3.connect(self.cachepath)) as cn:
            cr = cn.cursor()
            cr.execute("PRAGMA journal_mode=WAL;")
            cr.execute('insert into cache (hashvalue,response) values (?,?);', (self.createHash(url,method,data), json.dumps(response),))
            cn.commit()
    
    def saveCacheBulk(self, inputArray):
        if not inputArray or len(inputArray) == 0:
            return
            
        with closing(sqlite3.connect(self.cachepath)) as cn:
            cr = cn.cursor()
            cr.execute("PRAGMA journal_mode=WAL;")
            
            # Prepare batch data for bulk insert
            batch_data = []
            placeholders = []
            for cache_entry in inputArray:
                url, method, data, response = cache_entry
                hash_value = self.createHash(url, method, data)
                response_json = json.dumps(response)
                batch_data.extend([hash_value, response_json])
                placeholders.append("(?, ?)")
            
            # Single INSERT with multiple VALUES
            query = f"INSERT INTO cache (hashvalue, response) VALUES {', '.join(placeholders)}"
            cr.execute(query, batch_data)
            cn.commit()



    def loadCache(self, url, method, data):
        with closing(sqlite3.connect(self.cachepath)) as cn:
            cr = cn.cursor()
            cr.execute('select response from cache where hashvalue=?;', (self.createHash(url,method,data),))
            r = cr.fetchone()
            if not r is None:
                return json.loads(r[0])
 
    def createHash(self, url, method, data):
        data_string = ""
        try:
            if isinstance(data, dict):
                ordered_data = OrderedDict(sorted(data.items()))
                data_string = json.dumps(ordered_data)
            elif isinstance(data, list) and len(data)>0 and isinstance(data[0], dict):
                ordered_data = [OrderedDict(sorted(item.items())) for item in data]
                data_string = json.dumps(ordered_data)
            else:
                data_string = json.dumps(data)
        except:
            data_string = json.dumps(data)
        hashstr = f"{url}_{method}_{data_string}"
        return hashlib.sha1(hashstr.encode()).hexdigest()

 
    def apiAction(self, url, method = 'GET', in_json=None, usecache=None, noarray=False, bulkCacheUpdates=False, cacheUpdates=None, maxRetries=None):
        action_usecache = self.usecache
        if not usecache is None:
            action_usecache = usecache
        if 'http' not in url:
            url = f"{self.baseurl}{url}"
        starttime = time.perf_counter()
        curr_maxretries = self.maxretries
        if maxRetries != None:
            curr_maxretries = maxRetries
        adapter = HTTPAdapter(max_retries=Retry(
            respect_retry_after_header=False,
            total=curr_maxretries,
            backoff_factor=1,
            status_forcelist=[401, 403, 408, 500, 502, 503, 504], 
            allowed_methods=['GET','POST']
        ))
        if self.sessionpool.empty():
            session = requests.Session()
            session.mount('https://', adapter)
            if 'costquest' in url.lower():
                session.headers['apikey'] = self.apikey
        else:
            session = self.sessionpool.get()
        if method.upper() == 'GET':
            if in_json is not None:
                if len(in_json[0]) > 0:
                    beginstr = '?'
                    if '?' in url:
                        beginstr = '&'
                    url += f"{beginstr}{urllib.parse.urlencode(sorted(in_json[0].items()))}"
        if action_usecache:
            cache_result = self.loadCache(url, method, in_json)
            if not cache_result is None:
                self.sessionpool.put(session)  # added - return unused session to pool on cache hit
                endtime = time.perf_counter()
                self.count += 1
                if not self.quietmode:
                    print(f"API request ({self.count}/{self.total}) to CACHE {url} succeeded in {str(round(float(endtime-starttime),3))}s")
                return cache_result
        try:  # added - close session if the HTTP request raises an exception
            if method.upper() == 'GET':
                response = session.get(url, timeout=(self.conn_timeout, self.read_timeout))
            if method.upper() == 'POST':
                if noarray:
                    response = session.post(url, json=in_json[0], timeout=(self.conn_timeout, self.read_timeout))
                else:
                    response = session.post(url, json=in_json, timeout=(self.conn_timeout, self.read_timeout))
        except requests.exceptions.RequestException:
            session.close()
            raise
        if response.status_code == 429 or 'Retry-After' in response.headers:
            retryafter = int(response.headers.get('Retry-After', 60)) + 1
            print(f'Rate limiting encountered, waiting for {retryafter}s')
            session.close()  # added - discard session before retrying a rate-limited request
            time.sleep(retryafter + random.uniform(0, 1))
            return self.apiAction(url, method, None if method.upper() == 'GET' else in_json, usecache=usecache, noarray=noarray, bulkCacheUpdates=bulkCacheUpdates, cacheUpdates=cacheUpdates, maxRetries=maxRetries)
        elif response.status_code >= 400:
            print(f'API request failed with status code {response.status_code} and message {response.text} \n url: {url} \n method: {method} \n body: {in_json}')
            session.close()  # added - discard session before surfacing HTTP failure
            response.raise_for_status()
        else:
            self.sessionpool.put(session)
            endtime = time.perf_counter()
            self.count += 1
            if not self.quietmode:
                print(f"API request ({self.count}/{self.total}) to {method.upper()} {url} succeeded in {str(round(float(endtime-starttime),3))}s")
            if action_usecache:
                if bulkCacheUpdates:
                    cacheUpdates.append((url, method, in_json, response.json()))
                else:
                    self.saveCache(url, method, in_json, response.json())
            return response.json()

    def bulkApiAction(self, url, method, in_list, maxsize, workers=4, usecache=None, noarray=False, bulkCacheUpdates=False, startup_jitter=2):
        if startup_jitter < 0:
            raise ValueError('startup_jitter must be zero or a positive number of seconds')
        bulk_starttime = time.perf_counter()
        self.count = 0
        self.failedrequests = []
        results = []
        cacheUpdates = []

        if len(in_list) == 0:
            return results
        if method == 'GET':
            maxsize = 1
        if maxsize is not None and len(in_list) < maxsize:
            try:
                results = self.apiAction(url, method, in_list, usecache=usecache, bulkCacheUpdates=bulkCacheUpdates, cacheUpdates=cacheUpdates)
            except requests.exceptions.RequestException as e:
                if not self.ignoreerrors:
                    raise
                self.failedrequests.append({'url': url, 'method': method, 'body': in_list, 'error': str(e)})
                results = []
        else:
            if maxsize is not None:
                chunks = self.chunkList(in_list, maxsize)
            else:
                chunks = in_list
            self.total = len(chunks)
            q = queue.Queue()
            for chunk in chunks:
                q.put(chunk)
            def worker():
                first_request = True
                while True:
                    try:
                        chunk = q.get(block=False)
                        try:
                            if first_request and startup_jitter > 0:
                                time.sleep(random.uniform(0, startup_jitter))
                            first_request = False
                            result = self.apiAction(url, method, chunk, usecache=usecache, noarray=noarray, bulkCacheUpdates=bulkCacheUpdates, cacheUpdates=cacheUpdates)
                        except requests.exceptions.RequestException as e:
                            if not self.ignoreerrors:
                                raise
                            self.failedrequests.append({'url': url, 'method': method, 'body': chunk, 'error': str(e)})
                            q.task_done()
                            continue
                        if isinstance(result, list):
                            results.extend(result)
                        else:
                            results.append(result)
                        q.task_done()
                    except queue.Empty:
                        break
            with ThreadPoolExecutor(max_workers=workers) as executor:
                futures = [executor.submit(worker) for _ in range(workers)]
                for future in as_completed(futures):
                    future.result()
        self.total = 0

        # Write all cache updates in bulk if enabled
        if bulkCacheUpdates and len(cacheUpdates) > 0:
            self.saveCacheBulk(cacheUpdates)

        bulk_endtime = time.perf_counter()
        print(f"API bulk request for {len(in_list)} items to {method.upper()} {url} succeeded in {str(round(float(bulk_endtime-bulk_starttime),3))}s")
        return results

    def chunkList(self, list, size):
        return [list[i:i + size] for i in range(0, len(list), size)]


    def mergeList(self, in_list1, in_list2, key_name):
        keys2 = {}
        for l in in_list2:
            if str(l[key_name]) in keys2:
                raise Exception("mergeList() requires unique keys in in_list2")
            keys2[str(l[key_name])] = l
        for l in in_list1:
            if str(key_name) in l.keys():
                if l[key_name] != None:
                    if str(l[key_name]) in keys2:
                        l2 = keys2[str(l[key_name])]
                        for k2 in l2.keys():
                            if k2 not in l.keys():
                                l[k2] = keys2[str(l[key_name])][k2]
        return in_list1
    
    def transformList(self, in_list, mode, keys):
        out_list = copy.deepcopy(in_list)
        mode = mode.lower()
        if mode == 'select':
            for il in out_list:
                for k in list(il.keys()):
                    if not k in keys:
                        il.pop(k)
        elif mode == 'drop':
            for il in out_list:
                for k in list(il.keys()):
                    if k in keys:
                        il.pop(k)
        elif mode == 'rename':
            if type(keys) != dict:
                raise Exception("transformList() requires key value pairs of type dict for mode=rename")
            for il in out_list:
                for k in list(il.keys()):
                    if k in keys.keys():
                        il[keys[k]] = il.pop(k)
        else:
            raise Exception("Unsupported mode")
        return out_list

    def flattenList(self, in_list):
        return [flatten(il) for il in in_list]

    def csvRead(self, filepath):
        data = []
        count = 0
        with open(filepath, 'r', newline='') as csvfile:
            reader = csv.DictReader(csvfile)
            for row in reader:
                data.append(row)
                count += 1
        print(f"Read {len(data)} rows from file {filepath}")
        return data

    def csvWrite(self, filepath, in_list, fields = None, flatten = True):
        if flatten:
            flattened = self.flattenList(in_list)
        else:
            flattened = in_list
        if fields == None and flatten == True:
            fields = []
            for f in flattened:
                for k in f.keys():
                    if k not in fields:
                        fields.append(k)
        with open(filepath, 'w', newline='', encoding="utf-8") as csvfile:
            if fields != None:
                fieldnames = fields
            else:
                fieldnames = sorted(fields, reverse=True)
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(flattened)
        print(f"Wrote {len(flattened)} rows to file {filepath}")

    def jsonRead(self, filepath):
        with open(filepath, 'r', newline='') as rfile:
            return json.load(rfile)

    def jsonWrite(self, filepath, in_json):
        with open(filepath, 'w', newline='') as wfile:
            json.dump(in_json, wfile)
        print(f"Wrote data to file {filepath}")

    def getCredits(self, api, operation, method):
        for a in self.listapis:
            if a['api'] == api and a['operation'] == operation and a['method'] == method:
                return a['credits']
            
    def getMaxRequest(self, api, operation):
        for a in self.listapis:
            if a['api'] == api and a['operation'] == operation and a['method'] == 'POST':
                return a['maxrequest']
            
    def getFields(self, vintage, layer, datalevel=None, list_only=False):
        fields = self.apiAction(f'fabric/{vintage}/fields/{layer}', 'GET', usecache=False)
        
        if datalevel:
            fields = [f for f in fields if f['datalevel'] <= datalevel]

        if list_only == True:
            if datalevel:
                return [f['fieldname'] for f in fields if f['datalevel'] <= datalevel]
            else:
                return [f['fieldname'] for f in fields]
        else:
            return fields

    def collect(self, vintage, geojson, layer = 'locations', filter = None):
        pcs = time.perf_counter()
        results = []
        url = self.baseurl + f'fabric/{vintage}/collect3/{layer}'
        if filter is not None:
            url += "?" + urllib.parse.urlencode({'filter': filter})
        def doCollect(geojson):
            curr_result = self.apiAction(url, 'POST', geojson)
            if len(curr_result['continuations']) > 0:
                for c in curr_result['continuations']:
                    doCollect(c['body'])
            else:
                results.extend(curr_result['data'])
        doCollect(geojson)
        print(f'collect() completed in {time.perf_counter() - pcs:.4f}s')
        return sorted(list(set(results)))
    
    def attach(self, vintage, in_list, fields=None, layer='locations', datalevel=None, workers=4):
        pcs = time.perf_counter()
        if fields == None and datalevel == None:
            raise Exception("attach() requires either fields or datalevel be passed")
        if datalevel:
            fields = []
            apifields = self.getFields(vintage, layer)
            for af in apifields:
                if af['datalevel'] <= datalevel:
                    fields.append(af['fieldname'])
        fields = [x for x in fields if x != 'uuid']
        in_list = sorted(list(set([i for i in in_list if i is not None])))
        merge_list = []
        if self.getCredits('fabric','data','GET') * len(in_list) < self.getCredits('fabric','bulk','POST') * math.ceil(len(fields)/5) * math.ceil(len(in_list)/self.getMaxRequest('fabric','bulk')):
            if 'uuid' not in fields:
                fields.append('uuid')
            get_in_list = []
            for l in in_list:
                get_in_list.append({'uuid':l})
            results = self.bulkApiAction(self.baseurl + f'fabric/{vintage}/data/{layer}', 'GET', get_in_list, 1, workers)
            for r in results:
                for f in fields:
                    if f not in r.keys():
                        raise Exception('missing key requested for attach using data endpoint')
                for k in list(r.keys()):
                    if k not in fields:
                        r.pop(k, None)
            print(f'attach() completed in {time.perf_counter() - pcs:.4f}s')
            return sorted(results, key=lambda u: u['uuid'])
        else:
            fieldgroups = self.chunkList(fields, 5)
            results = []
            for fg in fieldgroups:
                fields = ','.join(fg)
                results.append(self.bulkApiAction(self.baseurl + f'fabric/{vintage}/bulk/{layer}?field={fields}', 'POST', in_list, self.getMaxRequest('fabric','bulk'), workers))
            merge_list = []
            if len(results)>1:
                for r in range(len(results)):
                    if r == 0:
                        merge_list = results[r]
                    else:
                        merge_list = self.mergeList(merge_list, results[r], 'uuid')
            else:
                merge_list = results[0]
            print(f'attach() completed in {time.perf_counter() - pcs:.4f}s')
            return sorted(merge_list, key=lambda u: u['uuid'])
    
    def locate(self, vintage, in_list, opt_tolerance = 0.5, parceldistancem = None, neardistancem = None, parceltolerancem = None, footprinttolerancem = None, matchtype = None, workers=4):
        pcs = time.perf_counter()
        for l in in_list:
            l['res'] = 4
        h3_assign = self.mergeList(in_list, self.bulkApiAction('geosvc/h3assign', 'POST', in_list, self.getMaxRequest('geosvc','h3assign'), 8), 'sourcekey')
        for l in in_list:
            l.pop('res', None)
        h3_unique = {}
        for r in h3_assign:
            if r['h3'] not in h3_unique.keys():
                h3_unique[r['h3']] = []
            h3_unique[r['h3']].append(r)
        print(f"Locating across {len(h3_unique)} h3_4s")
        results = []
        qs = {}
        if not parceldistancem is None:
            qs['parceldistancem'] = parceldistancem
        if not neardistancem is None:
            qs['neardistancem'] = neardistancem
        if not parceltolerancem is None:
            qs['parceltolerancem'] = parceltolerancem
        if not footprinttolerancem is None:
            qs['footprinttolerancem'] = footprinttolerancem
        if not matchtype is None:
            qs['matchtype'] = matchtype
        q = ''
        if len(qs) > 0:
            q = '?'
        credit_cost = self.getCredits('fabricext','locate','POST')
        single_requests = []
        bulk_requests = []
        for h3u in h3_unique:
            if len(h3_unique[h3u]) < credit_cost * opt_tolerance:
                for r in h3_unique[h3u]:
                    single_requests.append(r)
            else:
                bulk_requests.extend(self.chunkList(h3_unique[h3u],1000))
        results.extend(self.bulkApiAction(f"{self.baseurl}fabricext/{vintage}/locate{q}{urllib.parse.urlencode(qs)}", 'POST', bulk_requests, None, workers))
        results.extend(self.bulkApiAction(f"{self.baseurl}fabricext/{vintage}/locate{q}{urllib.parse.urlencode(qs)}", 'GET', single_requests, 1, workers))
        print(f'locate() completed in {time.perf_counter() - pcs:.4f}s')
        return sorted(results,key=lambda u: u.get('sourcekey',''))

    def match(self, vintage, in_list, workers=16, interpolate:bool = None, batch_size=None):
        pcs = time.perf_counter()
        results = []
        qstr = ''
        if interpolate and interpolate == True: qstr = '?interpolate=1'
        if len(in_list) * self.getCredits('fabricext','match','GET') < self.getCredits('fabricext','match','POST'):
            results = self.bulkApiAction(f'fabricext/{vintage}/match{qstr}', 'GET', in_list, 1, workers, startup_jitter=2)
        else:
            api_max = self.getMaxRequest('fabricext','match')
            if batch_size is not None:
                if not isinstance(batch_size, int) or batch_size <= 0:
                    raise ValueError('batch_size must be a positive integer')
                api_max = min(batch_size, api_max)
            results = self.bulkApiAction(f'fabricext/{vintage}/match{qstr}', 'POST', in_list, api_max, workers, startup_jitter=5)
        print(f'match() completed in {time.perf_counter() - pcs:.4f}s')
        return results

    def convert(self, filepath):
        pcs = time.perf_counter()
        url = f'{self.baseurl}geosvc/convert'
        with open(filepath, 'rb') as file:
            files = {'file': file}
            response = requests.post(url, files=files, headers={'apikey': self.apikey})
        if response.status_code != 200:
            print(f'convert failed with status code {response.status_code} and message {response.text} \n url: {url} \n filepath: {filepath}')
            raise Exception(f'Error converting file: {filepath}')
        else:
            print(f'convert() completed in {time.perf_counter() - pcs:.4f}s')
            return response.json()
