# cqazapi-pytools

* This is a python class providing easier access to CostQuest APIs.
* API definitions are at https://developer.costquest.com
* API documentation is available at https://apidocs.costquest.com

## Issues, Bugs, and Feature Requests

Please create an issue on this GitHub repository.



## Installation

Installation can be by either adding the repository as a submodule to an existing repository, or by cloning the repository.

### Option 1: Submodule

If you are including within another repository, add as a submodule.

```bash
git submodule add https://github.com/costquestassociates/cqazapi-pytools cqazapipytools
```

To get updates, you can do so by updating the submodule in the parent repository.
```bash
git submodule update --init --remote
```

### Option 2: Clone

If you are not including in a repository you can directly clone.

```bash
git clone https://github.com/costquestassociates/cqazapi-pytools cqazapipytools
```


### Requirements

Make sure to install the required packages from the `requirements.txt` file. If you are deploying using GitHub Actions, ensure the dependencies from this file are being installed. Errors relating to deployment are very common due to missing requirements.

```bash
pip install -r cqazapipytools/requirements.txt
```



### Usage

Usage is as simple as importing and then instantiating.
```python
from cqazapipytools import *
with cqazapipytools(apikey) as cp:
  response = cp.apiAction('fabric/vintages', 'GET')
print(response)
```

There are a few options when instantiating:
`cqazapipytools(apikey, baseurl='https://api.costquest.com/', cachepath=None, maxretries=3, quitemode=False, ignoreerrors=False, conn_timeout=10, read_timeout=120)`
* Must provide a valid CostQuest API key.
* Leave baseurl as default, typically.
* `cachepath` defines the path to a cache file. Example being `cachepath='C:\Temp\cache.db'` on windows or `cachepath='~/cache.db'` on linux.
  * Will be created if the file does not exist, but the directory must pre-exist.
  * This means that requests will be saved in a local sqlite database to avoid making the same request again. This helps when designing a process so as to not continually make the same requests and use credits needlessly.
  * It's up to the user to manage the cache. Fabric data is stable within a vintage, so TTL can typically be long.
  * If input data stays the same, PyTools will attempt to sort and make similar requests to increase cache hits. If the input data changes, there may be no cache hits. Single requests to `GET` endpoints are more likely to generate cache hits.
  * The cache can become very large. Consider having different cache files for different projects. Also consider using `clearCache()` or simply dropping the sqlite file when no longer needed.
  * If `usecache=False` for the `apiaction()` or `bulkApiAction()` functions that particular request or set of requests will skip caching, otherwise the global `usecache` setting will be used which is set to True when `cachepath` is provided.
* `maxretries` defines the global number of retries to attempt for failed requests.
* `quitemode` suppresses printed output if `True`.
* `ignoreerrors` is a boolean value that defaults to `False`. When `True` the `failedrequests` list will be populated and can be checked/accessed in the calling code. This will help prevent single errors in large bulk requests from stopping processing, but it's imperative that the client checks for `failedrequests`.
* `conn_timeout` is an int value in seconds that defaults to `10`. This is how long to attempt to connect to a remote HTTP service.
* `read_timeout` is an int value in seconds that defaults to `120`. This is how long a period of inactivity (no bytes received) from a remote HTTP service before the request is considered a failure.



## Functions

Certain functions re-use the same input parameters.
* `url` is an HTTP path.
  * If the `url` parameter does not include a root domain, the tools will automatically add on `baseurl` as the root.
* `method` is `GET` or `POST`.
* `vintage` is a valid YYYYMM fabric vintage. These can be identified using the `fabric/vintages` endpoint.
* `workers` is how many concurrent threads can be used to perform requests.



### apiAction

`apiAction(url, method, body, usecache=None, bulkCacheUpdates=False, cacheUpdates=None, maxRetries=None)`
* `body` is a python object being of type `list` or `dict` mirroring the JSON types of `array` and `object`. If `body` is provided for a `GET` request, it should be a dictionary and will be converted to query string parameters.
* `bulkCacheUpdates` defaults to `False`. When set to `True`, cache writes are deferred and collected in the `cacheUpdates` array instead of being written immediately. This improves performance for bulk operations by batching cache writes into a single database transaction.
* `cacheUpdates` is a list that collects cache entries when `bulkCacheUpdates=True`. Each entry is a tuple of `(url, method, data, response)`. This array is populated by `apiAction` and consumed by `bulkApiAction` for batch cache writing. Should be passed as an empty list `[]` when using bulk cache updates.
* `maxRetries` defines the number of retry attempts for failed requests. This will override the global setting if provided.

Returns an API response-like object.

This is used to make a single API call.



### bulkApiAction

`bulkApiAction(url, method, in_list, maxsize, *workers=4, *usecache, *bulkCacheUpdates, *startup_jitter=2)`
* `in_list` must be a list of items. It can be of any size.
* `maxsize` is the maximum number of items to request at once. If performing `GET` requests this will be made 1 regardless of what is passed in.
* `bulkCacheUpdates` defaults to `False`. When set to `True`, enables batch cache writing for improved performance. All cache updates from individual API calls are collected and written to the cache database in a single transaction at the end of the bulk operation. This significantly reduces database I/O overhead for large bulk operations.
* `startup_jitter` is the maximum random delay, in seconds, before each worker's first API call. It defaults to `2`; pass `0` to disable the delay.

Returns a list.

This will break up larger bulk requests into batches as well as spawn concurrent workers to speed up retrieval.



### mergeList

`mergeList(in_list1, in_list2, key_name)`
* `in_list1` must be of type `list` and it must contain entries of type `dict`.
* `in_list2` must be of type `list` and it must contain entries of type `dict`.
* `key_name` must be a unique key present in all dictionaries in `in_list1`.

Returns a list of dict.

This is a poor mans "join" of data. Given two lists of dict, it will combine them on the chosen `key_name`. An example of this would be passing in two lists with dictionaries containing a key of `uuid` that you want to bring data from `in_list2` to `in_list1`.

#### Considerations
* `key_name` values must be unique in `in_list2`.
* All items from `in_list1` will be returned regardless of whether a match was found in `in_list2`.
* Attributes that exist in `in_list2` with the same `key_name` will be added into the dict within `in_list1`.
* Think of it like a `left join` in T-SQL where the right side is required to have unique keys.



### transformList

`transformList(in_list, mode, keys)`
* `in_list` must be of type list and it must contain entries of type `dict`.
* `mode` controls what the function does.
  * `select` removes all keys in each dict that are not in the `keys` list.
  * `drop` drops all keys in each dict that are in the `keys` list.
  * `rename` changes key names as defined by a dict of key:value (current:new) passed into the `keys` value.
* `keys` is a list of strings for `mode` of `select` or `drop`. It is a dict for `rename`.

Returns a list of dict.



### flattenList

`flattenList(in_list)`
* `in_list` must be of type `list` and it must contain entries of type `dict`.

Returns a list of dict.

This will attempt to crudely flatten the data if there are complex objects provided (nested lists, dicts) into a list of dict.



### csvRead

`csvRead(filepath)`
* `filepath` is a path to a CSV file.

Returns a list of dict.



### csvWrite

`csvWrite(filepath, in_list)`
* `filepath` is a path to a CSV file. Will be overwritten if exists.
* `in_list` is a list of dict. If the dict contains additional objects (list, dict) they will be modified using the `flattenList()` function.
* `flatten` is an optional `True` or `False` parameter (defaults to `True`) that will not perform flattening, meaning the `in_list` must be a list of dict.



### jsonRead

`jsonRead(filepath)`
* `filepath` is a path to a JSON file.

Returns a python object.



### jsonWrite

`jsonWrite(filepath, object)`
* `filepath` is a path to a JSON file. Will be overwritten if exists.
* `object` is a python object.



### collect

`collect(vintage, geojson, layer='locations', filter=None)`
* `geojson` is a valid GeoJSON object.
* `layer` is a valid fabric data layer as defined by the `fabric/layers` API.
* `filter` is an OData style filter to limit the UUIDs returned to those matching the provided filter.
  * `building_type_code eq 'R'` filters to where `building_type_code` is `R`.

Returns a list of all fabric `uuid`s in a layer that fall within the given geojson object matching the optional filter.



### attach

`attach(vintage, in_list, fields, *layer, *workers)`
* `in_list` is a list of form `['uuid1','uuid2']`.
* `fields` is a list of fields to attach of form `['location_id','latitude','longitude']`.
* `layer` is the layer type, it defaults to `locations`. Valid layers can be identified using the `fabric/layers` endpoint.

Returns a list of dict.

Attaches data attributes to a list of `uuid`s.



### locate

`locate(vintage, in_list, *opt_tolerance, *parceldistancem, *neardistancem, *parceltolerancem, *footprinttolerancem, *matchtype)`
* `in_list` is a list of form `[{'sourcekey':'unique id','latitude':0,'longitude':0}]`.
* `opt_tolerance` is a value between 0 and 1. It defaults to 0.5.
* `parceldistancem` see API documentation.
* `neardistancem` see API documentation.
* `parceltolerancem` see API documentation.
* `footprinttolerancem` see API documentation.
* `matchtype` is a comma delimited list of matchtypes to utilize. Valid values are `FootprintParcel`, `Footprint`, `Parcel`, `Nearest`.

Returns a list of dict.

Automatically breaks up data into manageable geographic areas for calling the `locate` API across varying geographic areas.

#### Locate Usage Details
Since the `locate` API can only operate on data that spans less than 10,000 square kilometers there is a trade off when breaking up data spatially. The locate function within these tools will assign data to h3_4's and then bulk process within each of those. This works very well for densely clustered data, but poorly for sparse disparate data.

To address the challenge of dealing with disparate data, the `opt_tolerance` value defaults to 0.5 and can be set between 0 and 1. At 0, no optimization to preserve credits is performed and the process will make the fewest requests. At 1, the process optimizes to preserve as many credits as possible by calling the `GET` variant of the `locate` API. The fastest setting will vary based on the geographic distribution of the input data.



### match

`match(vintage, in_list, *workers)`
* `in_list` is a list with a format of either `[{'sourcekey':'unique id','text':'unparsed address'}]` or `[{'sourcekey':'unique id','house_number':'house_number','road':'road','unit':'unit','city':'city','state':'state','postcode':'postcode'}]`.

Returns a list of dict.

Performs address matching. Note that the `in_list` can be components or a full address.



### convert

`convert(filepath)`
* `filepath` is a path to a GIS file.

Returns a GeoJSON object for any polygons that exist within the GIS file (SHP, GPKG, KML, etc.). All other data is laundered. See documentation for API for more details.



## Demo Examples

### Data Pull
This shows a custom data pull for a KMZ file for `datalevel`=20. The fieldnames array controls the order of fields for the CSV export.
```python
from cqazapipytools import *
with cqazapipytools(os.environ['CQAPIKEY']) as cp:
    geojson = cp.convert('/mnt/c/Temp/data.kmz')
    collect = cp.collect('202412',geojson)
    attach = cp.attach('202412',collect,datalevel=20)
    cp.csvWrite('demo_data_output.csv', attach, fieldnames=cp.getFields('202412','locations',20,True))
```

### Address Matching
```python
from cqazapipytools import *
with cqazapipytools(os.environ['CQAPIKEY'], cachepath='cache_match.db') as cp:
    addresses = cp.csvRead('demo_match_input.csv')
    match = cp.match('202506',addresses)
    cp.csvWrite('demo_match_output.csv',match)
```

### Locate Coordinates
```python
from cqazapipytools import *
with cqazapipytools(os.environ['CQAPIKEY'], cachepath='cache_locate.db') as cp:
    coordinates = cp.csvRead('demo_locate_input.csv')
    locate = cp.locate('202506', coordinates)
    locate = cp.transformList(locate, 'rename', {'latitude':'source_latitude','longitude':'source_longitude'})
    cp.csvWrite('demo_locate_output.csv', cp.mergeList(locate, coordinates, 'sourcekey'))
```

### Coverage Pull
```python
from cqazapipytools import *
with cqazapipytools(os.environ['CQAPIKEY'], cachepath='cache.db') as cp:
    geojson = cp.apiAction('geosvc/libgetgeo/tiger/2020/counties?id=01001','GET')
    collect = cp.collect('202412',geojson)
    translate = cp.attach('fabricext/202412/translate?src=uuid&dest=location_id','POST', collect, 1000)
    coverage = cp.bulkApiAction('coverage/bdcfixed?vintage=202412', 'POST', [x['location_id'] for x in translate], 1000)
    cp.csvWrite('demo_coverage_output.csv', coverage)
```
