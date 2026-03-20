import numpy as np

class KinematicEngine:
    def __init__(self, max_velocity: float, acceleration: float, deceleration: float):
        """
        max_velocity: m/s
        acceleration: m/s^2
        deceleration: m/s^2
        """
        self.v_max = max_velocity
        self.acc = acceleration
        self.dec = deceleration
        
    def calculate_time(self, distance: float) -> float:
        """
        이동 거리(m)를 입력받아 가속/정속/감속 사이클을 거치는 정확한 이동 소요 시간(s) 반환
        """
        distance = abs(distance)
        if distance == 0:
            return 0.0
            
        # 가속/감속 시 최고 속도 도달에 필요한 시간 및 거리
        t_acc_full = self.v_max / self.acc
        t_dec_full = self.v_max / self.dec
        
        d_acc = 0.5 * self.acc * (t_acc_full ** 2)
        d_dec = 0.5 * self.dec * (t_dec_full ** 2)
        
        if distance >= (d_acc + d_dec):
            # 거리가 충분하여 정속(Constant Velocity) 구간이 존재하는 경우
            d_const = distance - d_acc - d_dec
            t_const = d_const / self.v_max
            return t_acc_full + t_const + t_dec_full
        else:
            # 거리가 짧아 최고 속도 도달 전 감속해야 하는 경우 (Triangle profile)
            # 수식 도출: d = 0.5 * v_p * t_a + 0.5 * v_p * t_d
            # t_a = v_p / a, t_d = v_p / d => d = 0.5 * v_p^2 * (1/a + 1/d)
            v_p = np.sqrt((2 * distance) / ((1 / self.acc) + (1 / self.dec)))
            return (v_p / self.acc) + (v_p / self.dec)
