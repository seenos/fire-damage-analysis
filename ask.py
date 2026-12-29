"""Question interface for terminals without browser support."""
import argparse,os,sys
from web.agent import answer,solar
from web.config import configured
if __name__=='__main__':
    # A redirected Korean Windows console may otherwise use CP949.
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):stream.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser()
    parser.add_argument('question')
    parser.add_argument('--use',default='공장시설')
    parser.add_argument('--wall',default='철골조')
    parser.add_argument('--floors',type=int,default=2)
    parser.add_argument('--target',default='prop',choices=['prop','cas'])
    parser.add_argument('--solar',action='store_true',help='Send question and selected evidence to Upstage')
    args=parser.parse_args()
    if args.solar and not configured('UPSTAGE_API_KEY'):parser.error('UPSTAGE_API_KEY is required')
    try:
        r=answer([args.use,args.wall,args.floors],args.target,args.question,solar if args.solar else None)
    except ValueError:
        parser.error('질문을 확인하세요. 앞뒤 공백을 제외한 질문 길이는 1~250자여야 합니다.')
    print(r['mode'],*r['tools'])
    print(*r['lines'],sep='\n')
