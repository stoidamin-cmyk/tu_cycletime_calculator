import numpy as np
from typing import List, Dict
from core.kinematics import KinematicEngine

class CarrierRoute:
    def __init__(self, carrier_id: int, route_baths: List[str], process_times: Dict[str, float], positions: Dict[str, float]):
        self.carrier_id = carrier_id
        self.route_baths = route_baths
        self.process_times = process_times
        self.positions = positions

class StaticScheduler:
    def __init__(self, kinematics: KinematicEngine, pick_time: float, drop_time: float):
        self.kin = kinematics
        self.pick_time = pick_time
        self.drop_time = drop_time

    def generate_single_carrier_timeline(self, start_time: float, route: CarrierRoute) -> List[Dict]:
        """
        정해진 시작 시간에 대해 단일 캐리어가 거치는 모든 이동 Job의 Timeline 역산 생성.
        Carrier 공정 조건을 만족하기 위해 Process Time 종료 지점에 TU가 정확히 맞춰 도착하여 Pick 하도록 Strict constraint 적용.
        """
        jobs = []
        current_time = start_time
        
        for i in range(len(route.route_baths) - 1):
            source_bath = route.route_baths[i]
            target_bath = route.route_baths[i+1]
            
            p_src = route.positions[source_bath]
            p_dst = route.positions[target_bath]
            move_time = self.kin.calculate_time(p_dst - p_src)
            
            job_start = current_time
            # Job 시간 = 픽업 + 이동 + 드롭다운 소요 시간
            job_end = current_time + self.pick_time + move_time + self.drop_time
            
            jobs.append({
                'carrier_id': route.carrier_id,
                'source': source_bath,
                'target': target_bath,
                'start_time': job_start,
                'end_time': job_end,
                'source_pos': p_src,
                'target_pos': p_dst
            })
            
            # 다음 픽업 지점은 '타겟 배스에서의 Process Time'을 정확히 채운 후
            if target_bath in route.process_times:
                current_time = job_end + route.process_times[target_bath]
                
        return jobs
        
    def check_conflict(self, all_jobs: List[Dict]) -> bool:
        """
        하나의 TU로 주어진 모든 Job Timeline을 겹치지 않고 달성 가능한지 검사.
        이전 목적지에서 다음 목적지까지의 Empty Move(빈 상태 이동) 거리를 포함.
        """
        # 시작 시간 순으로 Job 정렬
        sorted_jobs = sorted(all_jobs, key=lambda x: x['start_time'])
        
        for i in range(len(sorted_jobs) - 1):
            curr_job = sorted_jobs[i]
            next_job = sorted_jobs[i+1]
            
            # 현재 잡 끝난 곳(curr_job['target_pos'])에서 다음 잡 시작 곳(next_job['source_pos'])로 이동하는 빈 바구니 경로 소요 시간
            empty_move_dist = abs(next_job['source_pos'] - curr_job['target_pos'])
            empty_move_time = self.kin.calculate_time(empty_move_dist)
            
            # (현재 Job 종료 시간 + 위치 이동 소요 시간) > (다음 Job 시작 시간) 이면 Time Conflict (불가능한 스케줄)
            # Float 비교 오차 예방을 위해 1e-4 여유 둠
            if curr_job['end_time'] + empty_move_time > next_job['start_time'] + 1e-4:
                return True
                
        return False
        
    def find_optimal_takt_time(self, carrier_routes: List[CarrierRoute], sweep_range=(50, 1000), step=5) -> float:
        """
        연속 투입되는 캐리어들에 대해 충돌이 없는 최적(최소)의 Takt Time 탐색 알고리즘
        """
        for takt in np.arange(sweep_range[0], sweep_range[1], step):
            all_jobs = []
            for i, route in enumerate(carrier_routes):
                start_offset = i * takt
                jobs = self.generate_single_carrier_timeline(start_offset, route)
                all_jobs.extend(jobs)
                
            if not self.check_conflict(all_jobs):
                return float(takt)
                
        return -1.0 # 탐색 실패
