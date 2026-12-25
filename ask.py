"""Question interface for terminals without browser support."""
import argparse,os
from web.agent import answer,solar
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('question')
    parser.add_argument('--use',default='공장시설')
    parser.add_argument('--wall',default='철골조')
    parser.add_argument('--floors',type=int,default=2)
    parser.add_argument('--target',default='prop',choices=['prop','cas'])
    parser.add_argument('--solar',action='store_true',help='Send question and selected evidence to Upstage')
    args=parser.parse_args()
    if args.solar and not os.getenv('UPSTAGE_API_KEY'):parser.error('UPSTAGE_API_KEY is required')
    r=answer([args.use,args.wall,args.floors],args.target,args.question,solar if args.solar else None)
    print(r['mode'],*r['tools'])
    print(*r['lines'],sep='\n')
