import os,paired,commit_trace
os.environ['ALLOCATION_LADDER']='1'
for kind in ('baseline','candidate'):
    paired.build(kind,'Messages')
for i in range(4):
    for kind in ('baseline','candidate') if i%2==0 else ('candidate','baseline'):
        commit_trace.trial(kind+'Messages')
