#!/usr/bin/env python3
"""
Mailchimp Segmentation VoC Analysis (18-month window)
Reads 3 Slack channels (#hvc_feedback, #mc-hvc-escalations, #mc-feedback-summary),
filters for SEGMENTATION-related negative VOCs, classifies into bug/barrier/missing-feature
themes, aggregates HVC ($299+ MRR) exposure, and produces analysis.json.
"""
import json, re, os
from collections import defaultdict
from datetime import datetime

CHANNELS = {
    "C051Y4H98VB": "#hvc_feedback",
    "C095FJ3SQF4": "#mc-hvc-escalations",
    "C06EVEZ4ZTQ": "#mc-feedback-summary",
}
SLACK_BASE = "https://intuit-teams.slack.com/archives"

# ---------------- TOPICAL FILTER: SEGMENTATION ----------------
SEG_KW = re.compile(
    r'\b('
    # core segmentation primitives
    r'segment|segments|segmentation|segmented|segmenting|'
    r'sub.?segment|micro.?segment|macro.?segment|'
    # segment building blocks
    r'segment builder|segment editor|segment condition|segment rule|'
    r'segment overview|segment dropdown|segment criteria|saved segment|'
    r'static segment|dynamic segment|nested segment|combined segment|'
    r'group segment|segment group|segment folder|segment library|'
    # Mailchimp-specific segmentation primitives
    r'\btag\b|\btags\b|tagged|tagging|untagged|tag.?based|tag group|tag.?level|'
    r'\bgroup\b|\bgroups\b|grouping|grouped|interest group|interest groups|'
    r'merge field|merge tag|custom field|contact field|audience field|'
    # advanced segmentation
    r'predictive segment|engagement segment|behavioral segment|behaviour segment|'
    r'recency.frequency|RFM|customer lifetime|CLV.*segment|likely.*purchase|'
    r'\babandoned.*segment|engagement (?:tier|level|score|filter)|'
    # filtering / list operations that overlap segmentation
    r'filter (?:contact|subscriber|audience|list)|filter by (?:tag|segment|merge|field|group|date|location|status|source|signup|engagement|click|open|purchase)|'
    r'audience filter|list filter|contact filter|'
    r'(?:contact|subscriber) filter|search.*(?:and )?filter.*(?:contact|subscriber|audience)|'
    # send-to-segment language
    r'send to (?:a )?segment|send.*segment|target.*segment|'
    r'segment.*recipient|segment.*audience|'
    # segment count / data
    r'segment (?:count|size|number|total)|count of (?:segment|subscriber).*(?:condition|criteria)|'
    # segment errors / discrepancies
    r'segment.*(?:not show|missing|gone|disappear|0 contacts|zero|wrong count)|'
    r'segment.*(?:dropdown|drop down).*(?:not (?:show|display|available)|missing)|'
    # tag-specific operations
    r'tag (?:contact|subscriber|audience|user|list)|add (?:a )?tag|remove (?:a )?tag|'
    r'tag (?:management|cleanup|cleanup|organization)|bulk tag|mass tag|'
    # segment + automation/journey trigger crossover (still segmentation core)
    r'segment.*(?:trigger|automation|journey|flow|campaign)|'
    # explicit "build a segment" language
    r'build (?:a |the )?segment|create (?:a |the |new )?segment|new segment|'
    r'edit (?:a |the )?segment|delete (?:a |the )?segment|duplicate (?:a |the )?segment|'
    # segment limits
    r'segment (?:limit|maximum|max|conditions? limit|operator)|'
    r'\d+ condition (?:limit|max)|condition (?:limit|max).*segment|'
    # segment-specific UI elements
    r'select from your segments|select.*segment.*tag|saved segment.*(?:dropdown|list|menu)|'
    # archived / cleaned segments
    r'archived (?:contacts? )?(?:segment|filter)|cleaned.*segment|'
    # impacted product mentions
    r'\b(?:audiences?|contacts?) (?:and|or) segments?\b|audiences? & segments?'
    r')\b',
    re.I
)

NEG_CSAT = {"Terrible", "Poor", "Muy insatisfecho", "Poco satisfecho", "Pessimo", "Insatisfecho"}
POS_CSAT = {"Good", "Excellent", "Muy satisfecho", "Buono", "Satisfecho"}

NEG_KW = re.compile(
    r'\b(missing|removed|broken|wrong|issue|bug|frustrat|awful|worse|destroy|inaccurat|'
    r'doesn\'?t work|not working|fail|failed|cant|can\'?t|cannot|unable|stuck|hate|terrible|'
    r'crash|gone|deleted|disappeared|no longer|used to|complain|annoying|confusing|'
    r'difficult|impossible|nightmare|painful|hassle|takes forever|too long|too slow|'
    r'frustrating|frustrated|infuriat|maddening|clunky|outdated|buggy|glitch|limited|'
    r'inadequate|terrible|tedious)\b',
    re.I
)

CHURN_KW = re.compile(
    r'\b(churn|leave|cancel|cancell|switch|moving to|move to|migrating|migrated|gone to|'
    r'going to|done with mailchimp|leaving|left for|switched to|disable|deactivat|terminate|'
    r'considering (?:leaving|moving|switching|cancelling)|alternatives?|competitor|'
    r'klaviyo|hubspot|active.?campaign|brevo|sendinblue|constant contact|convertkit|'
    r'omnisend|mailerlite|moosend|sendgrid|drip|find another|other (?:platform|provider|tool|service))\b',
    re.I
)

# Anti-patterns — VOC mentions segment/tag/group keywords incidentally but is really off-topic
NON_SEG_FALSE_POSITIVES = re.compile(
    r'('
    # html/css "tag" — code, not segmentation tag
    r'html tag|html.*<\/?\w+>|<(?:p|div|span|a href|img|table|tr|td|h1|h2|h3)[\s>]|'
    r'merge tag(?:\s+(?:format|syntax|rendering|in (?:the )?(?:email|subject|preview|footer)))|'
    r'merge tag.*(?:not rendering|not working in (?:email|subject|preview)|FNAME)|'
    # "group" as in "agency group", "user group" or "Outlook group" - NOT interest group
    r'(?:my|our|the) (?:agency|user|focus|customer) group|'
    r'outlook (?:group|distribution)|google group|microsoft group|'
    # "tag" as in pricing/cost tag
    r'price tag|tag line|tagline|hashtag|#\w+'
    r')',
    re.I
)


# ---------------- THEME TAXONOMY (SEGMENTATION) ----------------
# (category, theme_name, [regex_patterns])
THEMES = [
    # ============== BUGS ==============
    ("bug", "Segment Count / Size Wrong or Doesn't Match Send",
     [r'segment (?:count|size|number|total).*(?:wrong|incorrect|0|zero|not match)',
      r'segment.*(?:shows?|displays?) (?:0|zero|wrong) (?:contact|subscriber|count|number)',
      r'(?:wrong|different|incorrect) (?:number|count) of (?:contact|subscriber).*segment',
      r'sent to (?:a )?segment.*(?:wrong|different|fewer|more) (?:number|count|contact)',
      r'segment.*(?:count|estimate).*(?:doesn.?t|does not) match',
      r'recipient count.*segment.*(?:wrong|incorrect)',
      r'(?:counter|estimate) (?:shows|says) (?:\d+ )?(?:but|when).*segment.*(?:actually|only)',
      r'(?:total|overall).*segment.*(?:wrong|incorrect|inflate|deflate)']),

    ("bug", "Segment Builder / Conditions Don't Apply Correctly",
     [r'segment (?:condition|criteria|rule).*(?:wrong|doesn.?t (?:apply|work|filter)|broken|fail)',
      r'(?:and|or) (?:logic|operator) in segment.*(?:wrong|broken|not work)',
      r'segment (?:builder|editor).*(?:wrong|broken|not work|fail|error)',
      r'(?:tag|merge field|field|date) (?:condition|filter|criteria) in segment.*(?:wrong|not work|broken)',
      r'segment (?:result|preview|output) (?:wrong|doesn.?t match|incorrect)',
      r'segment (?:returns?|includes|excludes) wrong (?:contact|subscriber|people)',
      r'segment.*(?:include|exclude).*(?:wrong|shouldn.?t|should not)',
      r'segment.*(?:contains|matches) (?:non.?subscribed|unsubscribed|cleaned|archived)',
      r'review segment.*(?:wrong|incorrect|broken)',
      r'segment (?:isn.?t|is not) showing (?:correct|right|expected)',
      r'segment.*(?:contact|subscriber).*(?:not in|shouldn.?t be)',
      r'segment (?:not (?:showing|filtering|excluding)|excludes wrong)']),

    ("bug", "Segment Dropdown Not Populating / Missing Segments",
     [r'segment (?:dropdown|drop down).*(?:not (?:show|display|populate|available)|missing|empty)',
      r'(?:select from your segments? or tags?|select.*segment.*tag).*(?:not (?:show|populate|display)|only.*tag|missing)',
      r'segment.*(?:in dropdown|in list).*(?:missing|not (?:show|appear|available))',
      r'cant (?:find|see) (?:my |the )?segment.*(?:in (?:the )?dropdown|in (?:the )?list|in (?:the )?menu)',
      r'segment.*(?:created|exists) but.*(?:not (?:show|appear|available|displayed))',
      r'(?:rss|campaign|flow|automation).*(?:trying|cant) (?:to )?find.*segment.*(?:not available|not show|missing)',
      r'segment.*(?:not loading|wont load|never loads?)',
      r'change between audiences.*segment.*(?:not show|missing|refresh)']),

    ("bug", "Tag Operations Broken (apply, remove, bulk)",
     [r'(?:add|apply|remove|bulk).*(?:tag|tags).*(?:broken|not work|fail|wrong|error)',
      r'tag.*(?:contact|subscriber).*(?:wrong|broken|not (?:applied|saved))',
      r'tag (?:assignment|application|removal).*(?:fail|broken|not work)',
      r'tagged.*(?:wrong|incorrect) (?:contact|subscriber|people)',
      r'bulk tag.*(?:fail|broken|not work|stuck)',
      r'tag.*(?:doesn.?t (?:save|apply|stick)|wont save|reverts)',
      r'(?:created|added) (?:a )?tag.*(?:doesn.?t (?:appear|show)|not (?:appearing|showing)|missing)']),

    ("bug", "Sort / Filter Resets in Segment / Audience Lists",
     [r'(?:sort|filter|sorting).*(?:segment|audience|contact).*(?:reset|broken|not work|wrong|default)',
      r'sort by .* (?:default|defaults?) (?:descending|ascending).*(?:segment|audience).*(?:wrong|not intuitive|broken)',
      r'(?:sort|filter).*reset.*(?:every|each|after|when|whenever|page)',
      r'segment overview.*sort.*(?:wrong|not intuitive|broken)',
      r'(?:can.?t|cannot) sort.*(?:after|once).*(?:filter|tag)',
      r'sort contacts? by (?:column|attribute).*(?:after|once).*(?:filter|tag|segment)']),

    ("bug", "Segment Loading / Performance / 'Never Loads' / 'Still Calculating'",
     [r'segment.*(?:never loads?|wont load|loading.*forever|stuck loading|infinite (?:loading|spinner))',
      r'(?:audience|contact|segment) list (?:never loads|wont load|loading animation but)',
      r'all audiences? list never loads',
      r'segments? (?:will not|wont|never|just doesn.?t) load',
      r'segment.*(?:slow|laggy|takes forever|sluggish)',
      r'(?:loading|spinner).*segment.*(?:forever|stuck|never)',
      r'segment is still calculating',
      r'this segment is still calculating',
      r'segments? (?:not |are not )?correctly pulling',
      r'segments? .*automatically refresh|manually re.?run.*segment',
      r'loading times for targeted segments',
      r'site .* (?:down|acting up).*segments?']),

    ("barrier", "Send-Time / Schedule Resets When Adjusting Target Segment",
     [r'send time.*segment.*(?:reset|change|automatically)',
      r'(?:adjust|change) (?:the )?(?:target )?segment.*send time.*(?:current day|reset|change)',
      r'when (?:i )?adjust the target segment.*send time',
      r'segment.*resend.*non.?openers? .*(?:exact same time|cant adjust|reset)',
      r'send.*segment.*time of (?:the )?day.*(?:cant|same|reset)']),

    ("barrier", "Groups Page / Interest Groups Hard to Access",
     [r'groups? page.*(?:hard|difficult|access|hidden|cant)',
      r'groups? page.*(?:more (?:and more )?difficult|increasingly)',
      r'(?:cant|cannot|hard to) (?:access|find|reach) (?:the )?groups? page',
      r'(?:interest |contact )?groups? .*(?:hidden|buried|hard|cant)',
      r'making groups? .*(?:confusing|hard|difficult|complex)']),

    ("missing", "Auto-Refresh / Real-Time Segment Updates (no manual re-run)",
     [r'segments? automatically refresh',
      r'segments? .*(?:without|cant) .*manually re.?run',
      r'real.?time view.*segment',
      r'live (?:view|update).*segment',
      r'segment.*(?:tied to|sync.*with).*(?:CRM|database|system)']),

    ("missing", "Duplicate-Audience Prevention / Force Tags Not New Audience",
     [r'creating new audiences? (?:and|but) adding existing contacts',
      r'duplicate contacts? .*audience',
      r'force.*(?:user|admin).*(?:use )?tags? (?:not|instead of) (?:new )?audience',
      r'guard.*against.*duplicate (?:audience|contact)',
      r'multiple audiences?.*duplicate.*billed?',
      r'charge(?:d|s).*for (?:the )?duplicate']),

    ("bug", "Tag Removal Doesn't Stick / Tagged Contacts Still in Send",
     [r'removed? (?:a )?tag.*(?:still|continue).*(?:included|in|appearing).*(?:campaign|test|send)',
      r'tag.*(?:saved|removed|deleted).*(?:still|continue) (?:include|appear|show)',
      r'tags?.*(?:dont|wont|wouldnt) (?:save|stick|persist|update)',
      r'tag.*screwed up.*(?:after|when).*upload',
      r'tags? .*somehow (?:screwed|wrong|broken)']),

    # ============== BARRIERS ==============
    ("barrier", "No Tag Exclusion / 'NOT Tagged' Without Per-Tag Filter",
     [r'find people (?:who )?aren.?t tagged',
      r'(?:contacts?|subscribers?|people).*(?:without|not)(?:.*)?(?:tag|tagged)',
      r'(?:filter|search) for (?:every|each) (?:single )?tag',
      r'no (?:way to )?(?:exclude|remove) (?:by )?tag',
      r'tag.*(?:exclusion|exclude).*(?:every|each)',
      r'(?:doesn.?t|does not|cannot|cant) (?:exclude|negate) (?:by )?tag',
      r'NOT tag.*(?:filter|condition|operator)']),

    ("barrier", "Tag / Segment Folder & Organization Missing",
     [r'(?:fold|folder|group).*(?:segment|tag)',
      r'(?:segment|tag).*(?:fold|folder|group)',
      r'(?:ability|need|want|missing) to (?:add )?folders?.*(?:segment|tag)',
      r'group segments? (?:into|by|with)',
      r'segments?.*one (?:big )?blob',
      r'segments?.*organi[sz](?:e|ation)',
      r'too many segments?.*(?:organi[sz]e|find|navigate|manage)',
      r'group tags?', r'tag (?:management|organization)',
      r'group (?:and )?filter audiences? by (?:those )?groups?',
      r'cant filter (?:audiences?|contacts?) by .* (?:tag|group)']),

    ("barrier", "Segment Builder UX Confusing / Steep Learning Curve",
     [r'segment (?:builder|editor).*(?:confusing|hard|difficult|complicated|steep|learning curve)',
      r'(?:hard|difficult|confusing).*build segment',
      r'segment.*(?:not intuitive|unintuitive|complex|complicated|painful)',
      r'(?:trying|tried) to build segments?.*(?:cant|not find|how|what)',
      r'(?:and|or) (?:logic|operator) in segment.*(?:confusing|hard)',
      r'nested (?:condition|rule).*segment.*(?:confusing|hard|impossible)',
      r'complex segment.*(?:cant|impossible|hard)',
      r'why (?:so|is it|is the).*(?:hard|confusing|difficult).*segment']),

    ("barrier", "Audience vs Segment vs List vs Group vs Tag — Naming Confusion",
     [r'(?:audience|list|segment|tag|group).*(?:vs|versus).*(?:audience|list|segment|tag|group)',
      r'don.?t know (?:the )?difference between (?:an? )?(?:audience|list|segment|tag|group)',
      r"what.?s the difference between (?:an? )?(?:audience|list|segment|tag|group)",
      r'(?:audience|list|segment|tag|group).*(?:naming|labels?|terminology) (?:confusing|unclear|misleading)',
      r'(?:naming|labels?|terminology).*(?:audience|list|segment|tag|group).*(?:confusing|wrong)',
      r'(?:list|audience).*(?:should be|is the same as).*(?:segment|group)',
      r'(?:why is|why are) (?:my |our |the )?(?:audience|list|segment|tag|group).*(?:not|different)',
      r'tags? (?:and|vs|versus) groups?',
      r'segments? (?:and|vs|versus) tags?',
      r'audiences?,? segments?,? (?:and )?tags?.*(?:bit )?confusing',
      r'audiences?[\s,]+segments?[\s,]+tags?',
      r'making groups? (?:is )?confusing',
      r'knowing when to use tags? or segments?',
      r'(?:not )?intuitive.*(?:tag|segment|group|audience).*(?:cost )?time',
      r'(?:audience|list|segment|tag|group) (?:setup|usage).*(?:not )?intuitive']),

    ("barrier", "Segment Limits — Too Few Conditions / Too Few Operators",
     [r'segment (?:limit|maximum|max).*(?:condition|operator|rule)',
      r'(?:condition|operator) limit.*segment',
      r'(?:only|just) \d+ condition.*segment',
      r'segment.*(?:only|just) (?:allows?|supports?) \d+',
      r'\d+ condition (?:limit|max|maximum)',
      r'\d+ rules? (?:limit|max|maximum)',
      r'cant add more.*(?:condition|rule|operator)',
      r'segment (?:condition|rule).*(?:limit|too few|not enough|inadequate)']),

    ("barrier", "Tag-Filtered Sort / Column Sort Broken on Filtered Lists",
     [r'sort contacts? by column.*(?:filter|tag)',
      r'cannot sort .*(?:after|once).*(?:filter|tag)',
      r'(?:sort|order) by.*after.*(?:tag|filter|segment)',
      r'(?:column|attribute) sort.*(?:filter|tag).*(?:not|cant|broken)',
      r'list of contacts (?:filtered|tagged).*(?:no sort|cant sort|wont sort)']),

    ("barrier", "Cross-Audience Search / Move Contacts Across Audiences",
     [r'search (?:for )?(?:a )?contact across (?:audiences?|lists?)',
      r'(?:move|transfer|copy) contact.*(?:between|across) (?:audiences?|lists?)',
      r'cross.?audience (?:search|filter|segment)',
      r'(?:no longer|cant|cannot) search.*contact.*(?:audiences?|lists?)',
      r'contact (?:in|on) multiple (?:audiences?|lists?).*(?:archive|edit)',
      r'archive .* contact .*(?:all|every) (?:list|audience)']),

    ("barrier", "Saved Segments Hard to Find / Reuse",
     [r'saved segment.*(?:hard to find|hidden|missing|cant (?:find|access|reuse))',
      r'(?:reuse|use again).*saved segment',
      r'(?:select|pick) (?:my |a )?saved segment',
      r'where (?:are|is) (?:my )?saved segments?',
      r'cant access.*saved segment',
      r'segment.*(?:disappeared|gone|missing).*saved']),

    ("barrier", "Sending to Segment — Recipient Selection Friction",
     [r'send to (?:a |the )?segment.*(?:hard|cant|difficult|broken|hidden)',
      r'(?:select|choose) segment.*(?:campaign|send|recipient).*(?:hard|cant|hidden)',
      r'recipient selection.*segment.*(?:friction|hard|painful|cant)',
      r'campaign.*(?:cant|hard).*select segment',
      r'(?:RSS|automation|flow|campaign).*(?:cant|hard).*find.*segment',
      r"select from your segments or tags.*(?:populate|show|missing)"]),

    ("barrier", "Archive / Cleaned Contact Segmentation Broken",
     [r'(?:archived?|cleaned) (?:contact|subscriber).*(?:segment|filter)',
      r'segment.*(?:archived?|cleaned)',
      r'cant segment (?:archived?|cleaned)',
      r'(?:archived?|cleaned) contact.*(?:not in|missing from|excluded from) segment',
      r'segment.*(?:include|exclude) (?:archived?|cleaned).*(?:wrong|shouldn.?t)']),

    ("barrier", "Segment Performance Visibility / Engagement Not Visible",
     [r'segment performance.*(?:not visible|hidden|cant see|missing)',
      r'segment.*(?:engagement|stats|metric|performance).*(?:not visible|hidden|missing)',
      r'(?:open rate|click rate|engagement) (?:per|by) segment.*(?:not (?:visible|shown)|missing)',
      r'cant (?:see|view) segment.*(?:engagement|performance|stats|metric)']),

    ("barrier", "Segment Builder Window / Layout Issues (UI cut off)",
     [r'segment builder.*(?:window|layout|scroll|cut off|hidden)',
      r'review segment.*(?:scroll|cant see|window|hidden)',
      r'segment.*(?:back button|button).*(?:hidden|cant see|cut off)',
      r'segment (?:builder|editor) .*(?:cant see|scrolled|cut off)']),

    ("barrier", "Tags Don't Stay in Alphabetical Order — Resort Required Constantly",
     [r'tags?.*(?:stay|kept|maintain).*(?:alpha|alphabetical) order',
      r'tags?.*(?:in )?alpha (?:order|ordered)',
      r'tags?.*(?:in )?alphabetical',
      r'(?:resort|re.?sort) (?:my )?tags?',
      r'tags?.*sort.*(?:every (?:other |few |\d+ )?(?:minute|time)|hinder|frustrating)',
      r'(?:i|we) (?:should|shouldn.?t)? have to (?:re)?sort.*tag',
      r'tags? need to (?:stay|be)']),

    ("barrier", "Sort Contacts in Segment by Column / Date Added — Removed",
     [r'(?:sort|sorting).*contacts? by (?:column|date|time|name|attribute).*segment',
      r'(?:sort|sorting).*(?:within )?segment.*(?:by|column|date|time|name)',
      r'(?:sort|order) by .* in (?:a |the )?segment',
      r'cannot sort .*(?:after|once).*segment',
      r'(?:no longer|cant|cannot|removed) (?:able to )?sort.*(?:within|in (?:a )?)?segment',
      r'sort.*segment.*(?:by date|by name|by column).*(?:remove|cant|gone|impossible)',
      r'restore the ability to sort by columns? in segment',
      r'sort segments? by (?:name|date created|date added)']),

    ("barrier", "Segment Builder Won't Let You Exit / Cancel-Required-To-Leave",
     [r'cannot leave (?:the )?segment builder',
      r'cant exit segment builder',
      r'segment builder.*(?:cancel|escape|leave|exit)',
      r'(?:exit|leave).*segment.*(?:without|cancel|save)',
      r'stuck in (?:the )?segment builder']),

    ("barrier", "Saved Segment Overwrites Existing — No 'Save As' / Versioning",
     [r'saved? segment.*(?:overwrite|replac)',
      r'(?:save as|save under different name|save separately).*segment',
      r'(?:not )?obviously clear that segments? when saved? will overwrite',
      r'segment.*(?:save).*(?:replace|overwrite).*(?:existing|original|previous)',
      r'(?:save|saving) segment.*(?:overrides?|replaces?)']),

    ("barrier", "Segment Auto-Renamed to Cryptic Names ('Targeted contacts 32xxx')",
     [r'segment(?:ed audience)? name (?:was )?(?:changed|renamed|auto.?named) to',
      r'targeted contacts? \d+',
      r'mysterious (?:name|thing).*(?:like )?targeted contacts',
      r'segment.*(?:cryptic|generic|auto.?generated) name',
      r'used to be easy.*see how I created.*segment.*tag',
      r'segmented audience name was changed']),

    ("barrier", "Cannot Edit / Adjust Segment After Setup — Re-do From Scratch",
     [r'cant (?:edit|adjust|modify|change|review) (?:the |a |my )?segment after',
      r'(?:cant|cannot|impossible|unable to) (?:revisit|review|change) (?:the )?(?:target )?segment',
      r'(?:set up|setup).*segment.*(?:cant|cannot) (?:review|adjust|change)',
      r'change.*segment.*(?:after|once).*(?:set|created|saved)',
      r'(?:adjust|edit).*segment.*re.?set.*whole thing',
      r'have to set the whole thing up (?:again|each|every)',
      r'I have to set the whole thing up each week',
      r'just change.*saved segment.*cant.*set the whole thing up']),

    ("barrier", "Tag Auto-Complete Broken / Tags Don't Show When Typing",
     [r'tags?.*don.?t show up when (?:i |you )?(?:start )?typ',
      r'tag (?:auto.?complete|autocomplete|type.?ahead).*(?:broken|not work|missing)',
      r'add tags? to.*(?:customer|contact|subscriber).*(?:tags? )?don.?t show',
      r'difficult to add tags? to existing',
      r'used to be (?:very )?simple.*tags?.*now',
      r'tags? .* (?:not appearing|missing) when (?:typing|searching)']),

    ("bug", "Bulk Tag / Bulk Action Broken on Audience",
     [r'(?:bulk|mass) (?:tag|delete|action|edit).*(?:broken|not work|fail|stuck|loading)',
      r'cannot bulk (?:tag|delete|edit)',
      r'bulk (?:delete|tag).*(?:button|action).*(?:not work|wont|broken)',
      r'red delete button.*(?:not delete|wont delete)',
      r'check(?:ed)? .*(?:not |never )?delete',
      r'only (?:way|able to) delete.*(?:open|dropdown|individually)',
      r'manually.*tag.*nothing.*loading',
      r'nothing is loading and I cannot bulk']),

    ("missing", "Recipient Activity Report — No Custom Field / Tag Output",
     [r'recipient activity (?:report|export|view).*(?:custom field|tag|field|column)',
      r'(?:custom field|tag|field).*(?:in|on) recipient activity',
      r'recipient activity.*(?:used to|missing|removed|stripped)',
      r'tag recipient.*indicator.*aggregator',
      r'recipient activity.*only.*email address']),

    ("missing", "API Access for Advanced Segments / Programmatic Segment Definition",
     [r'API.*(?:advanced )?segment',
      r'segment.*(?:through |via |through (?:the )?)?API',
      r'programmatic segment',
      r'create segments? (?:via|through|with) API',
      r'API.*(?:to|for) (?:create|build|edit) segments?']),

    ("missing", "Comparative / Multi-Segment Reporting (only small subset)",
     [r'comparative report.*(?:segment|small subset)',
      r'comparative report builder.*pulls (?:a |only )?small',
      r'(?:add )?more segments? to (?:comparative|multi.?segment) report',
      r'compare \d+ segments?',
      r'\d+ segments? .*(?:compare|comparison).*(?:scope|month|performance)',
      r'(?:revenue|engagement) (?:by|per) segment.*(?:report|aggregated)',
      r'how much revenue did .*audience segment generate']),

    ("barrier", "Tag Cleanup / Mass Tag Management Painful",
     [r'tag cleanup',
      r'(?:bulk|mass) tag (?:management|cleanup|delete|merge)',
      r'too many tags.*(?:manage|cleanup|delete|merge|combine)',
      r'(?:merge|combine|consolidate) tags?',
      r'duplicate tags?.*(?:cant|hard)',
      r'rename (?:multiple|many|bulk) tags?',
      r'tag.*(?:proliferation|sprawl|mess)']),

    # ============== MISSING FEATURES ==============
    ("missing", "Predictive / AI-Driven Segments (likely-to-purchase / churn-risk / CLV)",
     [r'predictive segment',
      r'AI.?driven segment', r'AI segment',
      r'likely.*purchase.*segment',
      r'churn.?risk.*segment',
      r'CLV.*segment|customer lifetime value.*segment',
      r'predicted.*(?:next|churn|purchase).*segment',
      r'klaviyo.*predictive',
      r'engagement (?:tier|level|score).*segment',
      r'RFM.*segment|recency frequency monetary',
      r'AI.*(?:tag|segment) (?:contact|subscriber)',
      r'smart segment']),

    ("missing", "Advanced Segmentation Logic (nested, parens, NOT, complex)",
     [r'(?:nested|nesting) (?:condition|rule|segment|logic)',
      r'parenthes.*(?:segment|condition)',
      r'(?:complex|advanced) (?:logic|rule|condition).*segment',
      r'NOT (?:operator|logic).*segment',
      r'(?:and|or) (?:logic|operator).*segment.*(?:more|need|missing|inadequate|complex)',
      r'(?:multiple|many) (?:nested )?(?:condition|rule).*segment.*(?:not enough|missing|need)',
      r'segment.*more (?:condition|operator|rule)',
      r'boolean.*segment',
      r'(?:if|else).*(?:logic|condition).*segment']),

    ("missing", "Segment Folders / Labels / Tags (organization)",
     [r'(?:fold|folder|group|label|tag).*(?:segment).*(?:add|need|want|wish|missing)',
      r'(?:add )?folders? (?:for|to|in) segments?',
      r'organi[sz]e segments? (?:by|into|with)',
      r'segment.*(?:naming convention|tagging convention)',
      r'segment library.*(?:fold|organi)']),

    ("missing", "Cross-Audience Segments / Segment Across Lists",
     [r'cross.?audience segment',
      r'segment across (?:audiences?|lists?)',
      r'(?:single |unified )?segment.*(?:multiple|all|across) (?:audiences?|lists?)',
      r'(?:join|merge|combine) (?:audiences?|lists?).*segment',
      r'segment.*spanning (?:audiences?|lists?)']),

    ("missing", "Segment Usage Analytics / Where-Used Tracking",
     [r'segment.*(?:usage|where used|used in)',
      r'which (?:campaign|automation|flow) (?:uses|using) (?:this |a |the )?segment',
      r'segment.*(?:dependency|reference)',
      r'(?:cant|cannot|hard to) (?:tell|see|find) where.*segment.*used']),

    ("missing", "Segment Versioning / History / Audit Log",
     [r'segment.*(?:version|history|audit|change log|revision)',
      r'(?:undo|revert|restore) segment',
      r'(?:who|when) (?:edited|changed|modified) (?:the |this )?segment',
      r'segment.*(?:rollback|previous version)']),

    ("missing", "Segment Templates / Starter Segments",
     [r'segment template',
      r'starter segment', r'pre.?built segment', r'default segment',
      r'common segment.*(?:template|preset)',
      r'segment library.*(?:template|preset|starter)']),

    ("missing", "Behavioral / Activity-Based Segmentation Beyond Open/Click",
     [r'behavioral segment',
      r'activity.?based segment',
      r'segment.*(?:page view|website visit|product view|browse)',
      r'(?:on.?site|web) behavior.*segment',
      r'segment by (?:event|action|activity)',
      r'custom event.*segment']),

    ("missing", "Geographic / Demographic Segmentation Improvements",
     [r'(?:geographic|demographic|location|region|country|state|city|zip|postal) segment',
      r'segment by (?:location|geography|country|state|zip|postal|region)',
      r'(?:age|gender|income|industry).*segment',
      r'demographic.*(?:segment|filter)']),

    ("missing", "Engagement-Based Send-Time / Suppression by Segment",
     [r'(?:suppress|exclude|hold).*(?:segment|tag).*(?:campaign|send)',
      r'send.?time optimization.*segment',
      r'frequency (?:cap|limit) by segment',
      r'do not send (?:to )?segment',
      r'segment.*(?:opt.?out|unsubscribe|suppression)']),

    ("missing", "Segment Search / Quick Find Within Segment Library",
     [r'(?:cant|cannot|need|want|missing).*search.*segment',
      r'search (?:for|by|within) segments?',
      r'find (?:a )?segment.*(?:quick|fast|easy)',
      r'segment.*(?:search bar|quick find|filter)']),
]


def extract_url_for_ts(channel_id, ts):
    ts_no_dot = ts.replace('.', '')
    return f"{SLACK_BASE}/{channel_id}/p{ts_no_dot}"


def parse_message_block(block, channel_id):
    rec = {"channel": CHANNELS.get(channel_id, channel_id), "channel_id": channel_id}

    # Skip bot / aggregator / channel-summary messages — not individual customer voices
    if re.search(
        r'Gen-VoCalyzer|Last \d+ (?:Week|Month) of Summary|Here is detailed feedback|'
        r'Here is a summary of the customer feedback|'
        r'Product Help \(CSM|Existing Customer Feedback Intake|'
        r'Mailchimp Support|HVC Product Feedback Received|'
        r'New HVC Product Feedback|chat ended',
        block, re.I):
        return None
    # Also skip messages where the "feedback" looks like a chat-support transcript or admin URL
    if re.search(r'Hello, my name is.*Mailchimp Support|peaches2/users/account', block, re.I):
        return None

    m = re.search(r'Message TS: ([\d.]+)', block)
    if m:
        ts = m.group(1)
        rec["ts"] = ts
        rec["date"] = datetime.fromtimestamp(float(ts)).strftime("%Y-%m-%d")
        rec["permalink"] = extract_url_for_ts(channel_id, ts)
    else:
        return None

    m = re.search(r'\*User ID:?\*\s*([0-9A-Za-z\-]+)', block)
    if not m:
        m = re.search(r'\*Customer UID\*?:?\s*([0-9A-Za-z\-]+)', block)
    if not m:
        m = re.search(r'user_id=([0-9A-Za-z\-]+)', block)
    rec["user_id"] = m.group(1) if m else None

    m = re.search(r'\*Customer Name\*?\s*:?\s*([^\n*]+)', block)
    rec["customer_name"] = m.group(1).strip() if m else None

    m = re.search(r'\*MRR:?\*\s*\$?([\d,]+(?:\.\d+)?)', block)
    if not m:
        m = re.search(r'\*MRR\*\s*\n\s*\$?([\d,]+(?:\.\d+)?)', block)
    if m:
        try: rec["mrr"] = float(m.group(1).replace(",", ""))
        except: rec["mrr"] = 0
    else:
        rec["mrr"] = 0

    m = re.search(r'\*CSAT:?\*\s*([A-Za-z\u00C0-\u017F ]+?)(?:\n|\*|$)', block)
    rec["csat"] = m.group(1).strip() if m else None

    m = re.search(r'\*PRS:?\*\s*(\d+)', block)
    rec["prs"] = int(m.group(1)) if m else None

    m = re.search(r'\*Plan:?\*\s*([^\n|*]+)', block)
    if not m:
        m = re.search(r'\|\s*\*?(Free|Standard|Essentials|Premium|Paid|Pro|Enterprise|Legacy)\s*plan?\*?', block)
    rec["plan"] = m.group(1).strip() if m else None

    m = re.search(r'\*Criticality\*?\s*:?\s*(P[0-3])', block)
    rec["criticality"] = m.group(1) if m else None

    m = re.search(r'\*Impacted Product\*?\s*:?\s*([^\n*]+)', block)
    rec["impacted_product"] = m.group(1).strip() if m else None

    m = re.search(r'\*Feedback:?\*\s*\n?(.+?)(?=\n\*|\nFS Session|\Z|====)', block, re.S)
    if not m:
        m = re.search(r'\*Feedback\*?(.+?)(?=====|\Z)', block, re.S)
    if m:
        feedback = m.group(1).strip()
        feedback = re.sub(r'\*<https://app\.fullstory.+?>\*', '', feedback)
        feedback = re.sub(r'<https://[^|]+\|FS Session Replay>', '', feedback)
        feedback = feedback.strip().strip('_').strip()
        rec["feedback"] = feedback
    else:
        rec["feedback"] = block[:500]

    m = re.search(r'\*Page URL:?\*\s*<([^|>]+)', block)
    rec["page_url"] = m.group(1) if m else None

    return rec


def is_segmentation_related(rec):
    if not rec or not rec.get("feedback"):
        return False
    text = (rec["feedback"] + " " + (rec.get("impacted_product") or "") + " " + (rec.get("page_url") or ""))
    if NON_SEG_FALSE_POSITIVES.search(text):
        # Allow only if a strong segmentation anchor is also present
        strong = re.search(
            r'\b(?:segment|segmentation|tag (?:contact|subscriber|audience)|interest group|'
            r'(?:add|create|build|edit) (?:a |the )?segment|segment (?:builder|editor|condition|dropdown)|'
            r'tag.*(?:exclusion|exclude|filter)|saved segment|combined segment)\b', text, re.I)
        if not strong:
            return False
    if SEG_KW.search(text):
        return True
    impacted = (rec.get("impacted_product") or "").lower()
    if any(k in impacted for k in ["segment", "audience", "contact", "tag", "group", "list"]):
        return True
    return False


def is_negative(rec):
    if rec.get("criticality") in {"P0", "P1"}:
        return True
    csat = rec.get("csat")
    if csat in NEG_CSAT:
        return True
    if rec.get("prs") is not None and rec["prs"] <= 4:
        return True
    feedback = rec.get("feedback", "")
    if csat == "Average" and NEG_KW.search(feedback):
        return True
    if csat in POS_CSAT and CHURN_KW.search(feedback):
        return True
    if csat is None and (NEG_KW.search(feedback) or CHURN_KW.search(feedback)):
        return True
    return False


def classify_theme(rec):
    feedback = (rec.get("feedback") or "").lower()
    impacted = (rec.get("impacted_product") or "").lower()
    text = feedback + " " + impacted

    best, best_score, best_cat = None, 0, None
    for category, theme, patterns in THEMES:
        score = sum(1 for p in patterns if re.search(p, text, re.I))
        if score > best_score:
            best_score, best, best_cat = score, theme, category

    if best is None:
        if re.search(r'(missing|need|want|wish|should have|add|please add|feature request)', feedback, re.I):
            return "missing", "Other Missing Segmentation Features"
        if re.search(r'(broken|bug|wrong|fail|crash|not work|never|doesn\'?t)', feedback, re.I):
            return "bug", "Other Segmentation Bugs"
        return "barrier", "Other Segmentation Barriers"
    return best_cat, best


def has_churn_signal(rec):
    return bool(CHURN_KW.search(rec.get("feedback", ""))) or rec.get("criticality") in {"P0", "P1"}


def main():
    base = "/Users/dprabhakara/cursor"
    files = [
        ("C051Y4H98VB", f"{base}/voc_raw_C051Y4H98VB.jsonl"),
        ("C095FJ3SQF4", f"{base}/voc_raw_C095FJ3SQF4.jsonl"),
        ("C06EVEZ4ZTQ", f"{base}/mc-segmentation-voc/feedback_summary_p1.json"),
        ("C06EVEZ4ZTQ", f"{base}/mc-segmentation-voc/feedback_summary_p2.json"),
        ("C06EVEZ4ZTQ", f"{base}/mc-segmentation-voc/feedback_summary_p3.json"),
        ("C06EVEZ4ZTQ", f"{base}/mc-segmentation-voc/feedback_summary_p4.json"),
    ]

    all_records = []
    for channel_id, path in files:
        if not os.path.exists(path):
            print(f"WARN: missing {path}")
            continue
        with open(path) as f:
            for line in f:
                try: d = json.loads(line.strip())
                except json.JSONDecodeError: continue
                text = d.get("messages", "")
                if not isinstance(text, str): continue
                blocks = re.split(r'(?:^|\n)(?:===)\s*Message from ', text)
                for blk in blocks[1:]:
                    rec = parse_message_block("=== Message from " + blk, channel_id)
                    if rec:
                        all_records.append(rec)

    seen, deduped = set(), []
    for r in all_records:
        key = (r.get("user_id"), (r.get("feedback") or "")[:200])
        if key in seen: continue
        seen.add(key)
        deduped.append(r)

    seg_negs = [r for r in deduped if is_segmentation_related(r) and is_negative(r)]

    print(f"Raw Slack messages parsed:                 {len(all_records)}")
    print(f"After dedup:                               {len(deduped)}")
    print(f"Segmentation-related & negative:           {len(seg_negs)}")
    print(f"Of those, HVC ($299+ MRR):                 {sum(1 for r in seg_negs if r['mrr'] >= 299)}")

    for r in seg_negs:
        cat, theme = classify_theme(r)
        r["category"] = cat
        r["theme"] = theme
        r["churn_signal"] = has_churn_signal(r)

    by_theme = defaultdict(lambda: {
        "category": None, "vocs": [], "user_ids": set(), "hvc_user_ids": set(),
        "total_mrr": 0, "hvc_mrr": 0, "churn_signals": 0,
    })

    user_mrr = {}
    for r in seg_negs:
        if r.get("user_id") and r.get("mrr"):
            user_mrr[r["user_id"]] = max(user_mrr.get(r["user_id"], 0), r["mrr"])

    for r in seg_negs:
        b = by_theme[r["theme"]]
        b["category"] = r["category"]
        b["vocs"].append(r)
        if r.get("user_id"):
            b["user_ids"].add(r["user_id"])
            mrr = user_mrr.get(r["user_id"], 0)
            if mrr >= 299:
                b["hvc_user_ids"].add(r["user_id"])
        if r.get("churn_signal"):
            b["churn_signals"] += 1

    for theme, b in by_theme.items():
        b["total_mrr"] = sum(user_mrr.get(uid, 0) for uid in b["user_ids"])
        b["hvc_mrr"] = sum(user_mrr.get(uid, 0) for uid in b["hvc_user_ids"])
        b["voc_count"] = len(b["vocs"])
        b["unique_users"] = len(b["user_ids"])
        b["hvc_users"] = len(b["hvc_user_ids"])
        b["priority_score"] = (
            b["hvc_mrr"] / 1000.0
            + b["voc_count"] * 0.5
            + b["churn_signals"] * 3
            + b["hvc_users"] * 2
        )

    for theme, b in by_theme.items():
        b["vocs"].sort(key=lambda r: (
            0 if r.get("criticality") == "P0" else
            1 if r.get("criticality") == "P1" else
            2 if r.get("criticality") == "P2" else 3,
            -float(r.get("mrr", 0))
        ))

    output = {
        "generated_at": datetime.now().isoformat(),
        "date_range": {
            "start": "2024-11-08",
            "end": "2026-05-08",
            "months": 18,
        },
        "totals": {
            "raw_messages": len(all_records),
            "deduped": len(deduped),
            "segmentation_negative": len(seg_negs),
            "hvc_segmentation_negative": sum(1 for r in seg_negs if r["mrr"] >= 299),
            "total_mrr_exposure": sum(user_mrr.values()),
            "hvc_mrr_exposure": sum(m for m in user_mrr.values() if m >= 299),
        },
        "themes": {}
    }

    sorted_themes = sorted(by_theme.items(), key=lambda kv: -kv[1]["priority_score"])
    for theme, b in sorted_themes:
        sample_vocs = []
        for v in b["vocs"]:
            sample_vocs.append({
                "date": v.get("date"),
                "user_id": v.get("user_id"),
                "customer_name": v.get("customer_name"),
                "mrr": v.get("mrr"),
                "csat": v.get("csat"),
                "prs": v.get("prs"),
                "criticality": v.get("criticality"),
                "channel": v.get("channel"),
                "permalink": v.get("permalink"),
                "feedback": (v.get("feedback") or "")[:600],
                "is_hvc": v.get("mrr", 0) >= 299,
                "churn_signal": v.get("churn_signal"),
                "is_research": False,
            })
        output["themes"][theme] = {
            "category": b["category"],
            "voc_count": b["voc_count"],
            "unique_users": b["unique_users"],
            "hvc_users": b["hvc_users"],
            "total_mrr": b["total_mrr"],
            "hvc_mrr": b["hvc_mrr"],
            "churn_signals": b["churn_signals"],
            "priority_score": round(b["priority_score"], 1),
            "samples": sample_vocs,
        }

    with open("/Users/dprabhakara/cursor/mc-segmentation-voc/analysis.json", "w") as f:
        json.dump(output, f, indent=2)

    print("\n=== TOP 20 SEGMENTATION THEMES BY PRIORITY SCORE ===")
    for theme, b in sorted_themes[:20]:
        print(f"  [{b['category'].upper():8}] {theme}")
        print(f"           VoCs:{b['voc_count']}  Users:{b['unique_users']}  HVCs:{b['hvc_users']}  HVC$:{b['hvc_mrr']:,.0f}  Churn:{b['churn_signals']}  Score:{b['priority_score']:.1f}")
    print(f"\nTotal themes: {len(sorted_themes)}")
    print(f"Saved to /Users/dprabhakara/cursor/mc-segmentation-voc/analysis.json")


if __name__ == "__main__":
    main()
